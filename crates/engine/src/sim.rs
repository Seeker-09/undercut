//! One future of the race, played lap by lap: every car runs, wears its tyres, gets held up,
//! passes, breaks down, waits behind the safety car and is called in by a team that weighs it.
//!
//! Cars move by lap number: lap `n` is run by every car before any car runs lap `n + 1`, so a
//! lapped car meets only the cars it is racing. Cautions live on the race clock, which all cars
//! share.

use crate::chance::{Chance, happens};
use crate::pace::{Truth, index};
use crate::params::{Caution, Params, Policy};
use crate::plan::{GAIN_CAP_S, Owed, Plan, Tyres, slow};
use crate::race::{Race, Status, Tyre};
use crate::seen::{Seen, seconds};
use crate::state::status_at;

/// Within this at the line, a car may pass the one ahead on the next lap.
const CLOSE_S: f64 = 1.5;
/// A car held up crosses the line this far behind.
const HELD_S: f64 = 0.6;
/// The gap between cars queued behind the safety car.
const QUEUE_S: f64 = 0.8;
/// How much longer than usual a lap takes when catching the safety car's queue: about a virtual
/// safety car's pace, which is what the cars are held to.
const CATCHING: f64 = 1.3;
/// The share of a lap, at racing speed, before the safety car has found the leader: until then
/// every car is held to the same pace and the gaps stay.
const PICKED_UP: f64 = 0.7;
/// The least a caution has left to run once it is out, in laps.
const LEAST: f64 = 0.2;
/// The stops whose luck is drawn ahead; later ones reuse the last.
const STINTS: usize = 6;
/// A rival this close at the line can be undercut, or can undercut.
const DUEL_S: f64 = 3.0;
/// A car this close ahead after a stop holds the stopper up.
const TRAFFIC_S: f64 = 2.0;
/// About when a car reaches the pit entry before the line: what the track is then is what its stop
/// costs.
const ENTRY_MS: i64 = 5_000;
/// A gain past this is the rules speaking: the car must stop.
const MUST_S: f64 = 500.0;

/// What a team does with the car asked about.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Call {
    /// In at the end of this lap for this compound (0 soft, 1 medium, 2 hard), then as it pays.
    Pit(usize),
    /// Stay out this lap, then stop when it pays.
    Stay,
    /// Stay out until this lap, then in for this compound, unless a caution makes an earlier stop
    /// pay.
    WaitUntil(u32, usize),
    /// What teams usually do: the car is one of the field.
    Usual,
}

/// Where a stop under way stands.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Stopping {
    No,
    /// It enters at the end of the lap it is on.
    Entering,
    /// It is on its out lap; `false` where its new tyres have not been seen.
    Out(bool),
}

/// One car at the moment of the call.
#[derive(Debug, Clone, PartialEq)]
struct Start {
    running: bool,
    done: u32,
    tyres: Tyres,
    sets: [u32; 3],
    stopping: Stopping,
    /// The track's state when it last came in.
    under: Status,
    /// The laps it stopped at the end of.
    stops: Vec<u32>,
}

/// The race at the moment of the call, laid out for the simulation.
#[derive(Debug, Clone)]
pub struct Field {
    cars: Vec<Start>,
    /// `lines[lap][car]` in seconds, for the laps already run.
    lines: Vec<Vec<f64>>,
    now: f64,
    since: f64,
    status: Status,
    first: u32,
    laps: u32,
}

impl Field {
    /// Reads the timing screen; `None` before every running car has ended a lap.
    #[must_use]
    pub fn new(race: &Race, seen: &Seen, params: &Params) -> Option<Self> {
        let cars: Vec<Start> = race
            .cars
            .iter()
            .map(|car| start(race, seen, car.number, params))
            .collect();
        let first = cars.iter().filter(|c| c.running).map(|c| c.done).min()?;
        (first > 0).then(|| Self {
            cars,
            lines: seen.lines.clone(),
            now: seconds(seen.state.t_ms),
            since: seconds(seen.state.status_since_ms),
            status: seen.state.status,
            first,
            laps: race.laps,
        })
    }

    /// The lap each car is on.
    #[must_use]
    pub fn lap_of(&self, car: usize) -> u32 {
        self.cars[car].done + 1
    }

    /// Whether this car is still running and not already in the pits.
    #[must_use]
    pub fn can_be_called(&self, car: usize) -> bool {
        let c = &self.cars[car];
        c.running && c.stopping != Stopping::Entering && c.stopping != Stopping::Out(false)
    }

    /// The stop this car could make at the end of the lap it is on, as its pit wall sees it.
    #[must_use]
    pub fn weigh(&self, car: usize, plan: &Plan) -> Weighed {
        let lap = self.lap_of(car);
        let left = (self.laps - lap) as usize;
        let line = &self.lines[lap as usize - 1];
        let order: Vec<usize> = (0..self.len())
            .filter(|&i| self.cars[i].running && line[i].is_finite())
            .collect();
        let stopped: Vec<bool> = self
            .cars
            .iter()
            .map(|c| c.stops.contains(&(lap - 1)))
            .collect();
        let loss = plan.stop_s(self.status);
        let (cover, traffic) = around(car, &order, |i| line[i], &stopped, loss);
        let gain = plan.gain(self.cars[car].tyres, left, self.status);
        Weighed {
            gain: gain.clamp(-GAIN_CAP_S, GAIN_CAP_S),
            caution: self.status != Status::Green,
            cover,
            traffic,
            age: f64::from(self.cars[car].tyres.age) / f64::from(self.laps),
            run: f64::from(lap) / f64::from(self.laps),
        }
    }

    /// How many cars started.
    #[must_use]
    pub fn len(&self) -> usize {
        self.cars.len()
    }

    /// Whether there is no car.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.cars.is_empty()
    }
}

fn start(race: &Race, seen: &Seen, number: u32, params: &Params) -> Start {
    let slicks = |t: Tyre| if t.is_slick() { index(t) } else { 1 };
    let Some(now) = seen.state.car(number) else {
        return Start {
            running: false,
            done: 0,
            tyres: Tyres {
                compound: 1,
                age: 0,
                owed: Owed {
                    sets: 0,
                    compound: false,
                },
                new: [false; 3],
            },
            sets: [0; 3],
            stopping: Stopping::No,
            under: Status::Green,
            stops: vec![],
        };
    };
    let compounds = u32::try_from(now.used.len()).unwrap_or(3);
    let sets = Tyre::SLICKS.map(|t| now.new_sets.get(&t).copied().unwrap_or(0));
    let stopping = match now.stops.last() {
        Some(&lap) if lap == now.laps_done + 1 => Stopping::Entering,
        Some(&lap) if lap == now.laps_done && lap > 0 => Stopping::Out(!now.in_pit),
        _ => Stopping::No,
    };
    // A set counts once it is on the car: the simulation fits the ones still to come.
    let to_come = matches!(stopping, Stopping::Entering | Stopping::Out(false));
    let fitted = u32::try_from(now.stops.len()).unwrap_or(9) + u32::from(!to_come);
    Start {
        running: !now.stopped && now.laps_done > 0,
        done: now.laps_done,
        tyres: Tyres {
            compound: slicks(now.tyre),
            age: now.tyre_age + 1,
            owed: Owed {
                sets: u8::try_from(params.rules.sets_needed.saturating_sub(fitted)).unwrap_or(2),
                compound: compounds < params.rules.compounds_needed,
            },
            new: sets.map(|n| n > 0),
        },
        sets,
        stopping,
        under: status_at(race, now.crossed_ms - ENTRY_MS).0,
        stops: now.stops.clone(),
    }
}

/// Every random number one future needs, drawn before it starts, so that each option meets the
/// same safety cars, slow stops and lap times.
#[derive(Debug, Clone, Default)]
pub struct Luck {
    cars: usize,
    first: u32,
    lap: Vec<f64>,
    pass: Vec<f64>,
    call: Vec<f64>,
    stint: Vec<f64>,
    stop: Vec<f64>,
    slow_stop: Vec<f64>,
    retires: Vec<u32>,
    cautions: Vec<Slowed>,
}

/// The race slowed from one moment to another.
#[derive(Debug, Clone, Copy)]
struct Slowed {
    from: f64,
    to: f64,
    status: Status,
    /// When the safety car has the leader behind it and the rest begin to catch up.
    picked_up: f64,
}

impl Luck {
    /// Draws one future's luck.
    pub fn draw(&mut self, field: &Field, truth: &Truth, params: &Params, chance: &mut Chance) {
        self.cars = field.len();
        self.first = field.first;
        let each = (field.laps + 1 - field.first) as usize * self.cars;
        let fill = |to: &mut Vec<f64>, n: usize, mut draw: Box<dyn FnMut() -> f64 + '_>| {
            to.clear();
            to.extend((0..n).map(|_| draw()));
        };
        fill(&mut self.lap, each, Box::new(|| chance.normal()));
        fill(&mut self.pass, each, Box::new(|| chance.unit()));
        fill(&mut self.call, each, Box::new(|| chance.unit()));
        let stints = self.cars * STINTS;
        fill(&mut self.stint, stints, Box::new(|| chance.normal()));
        fill(&mut self.stop, stints, Box::new(|| chance.normal()));
        let (share, extra) = (params.stop.slow_share, params.stop.slow_extra_s);
        let slow = Box::new(|| {
            let (goes_wrong, by) = (chance.unit() <= share, chance.wait(extra));
            if goes_wrong { by } else { 0.0 }
        });
        fill(&mut self.slow_stop, stints, slow);
        let mean = 1.0 / params.field.retire_per_lap.max(1e-6);
        self.retires.clear();
        self.retires.extend(field.cars.iter().map(|c| {
            #[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)] // capped first
            let laps = chance.wait(mean).min(1e6) as u32;
            c.done + 1 + laps
        }));
        self.draw_cautions(field, truth, params, chance);
    }

    fn draw_cautions(
        &mut self,
        field: &Field,
        truth: &Truth,
        params: &Params,
        chance: &mut Chance,
    ) {
        let lap_s = truth.car(0, field.first);
        let odds = params.cautions;
        // How long one lasts, given that it already has lasted `past`: drawn until it has.
        let lasts = |c: &Caution, past: f64, chance: &mut Chance| {
            for _ in 0..20 {
                let long = c.laps + c.laps_sd * chance.normal();
                if long > past.max(LEAST) {
                    return long * lap_s;
                }
            }
            (past + 2.0 * LEAST) * lap_s
        };
        self.cautions.clear();
        let mut add = |from: f64, to: f64, status: Status| {
            self.cautions.push(Slowed {
                from,
                to,
                status,
                picked_up: from + PICKED_UP * lap_s * CATCHING,
            });
        };
        let mut clock = field.now;
        let past = (clock - field.since) / lap_s;
        let open = match field.status {
            Status::Green => None,
            Status::ScEnding => Some((clock + 0.7 * lap_s, Status::Sc)),
            Status::Vsc => Some((field.since + lasts(&odds.vsc, past, chance), Status::Vsc)),
            Status::Sc | Status::Red => {
                Some((field.since + lasts(&odds.sc, past, chance), Status::Sc))
            }
        };
        if let Some((to, status)) = open {
            clock = to.max(clock + LEAST * lap_s);
            // Coming in, the safety car has long since had everyone behind it.
            let since = if field.status == Status::ScEnding {
                0.0
            } else {
                field.since
            };
            add(since, clock, status);
        }
        let flag = clock + f64::from(field.laps + 1 - field.first) * lap_s * 1.5;
        let kinds = [
            (odds.sc, Status::Sc),
            (odds.vsc, Status::Vsc),
            (odds.red, Status::Red),
        ];
        let rate: f64 = kinds.iter().map(|(c, _)| c.per_lap).sum();
        loop {
            clock += chance.wait(lap_s / rate.max(1e-9));
            if clock > flag {
                return;
            }
            let mut which = chance.unit() * rate;
            let (kind, status) = kinds
                .into_iter()
                .find(|(c, _)| {
                    which -= c.per_lap;
                    which <= 0.0
                })
                .unwrap_or(kinds[0]);
            // Stopped or not, a red flag leaves the field queued behind the safety car.
            let kind = if status == Status::Red { odds.sc } else { kind };
            let to = clock + lasts(&kind, 0.0, chance);
            add(clock, to, status);
            clock = to;
        }
    }

    fn at(&self, lap: u32, car: usize) -> usize {
        (lap - self.first) as usize * self.cars + car
    }

    fn status(&self, t: f64) -> Status {
        self.cautions
            .iter()
            .find(|c| c.from <= t && t < c.to)
            .map_or(Status::Green, |c| c.status)
    }
}

/// How a future ended.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Ending {
    /// Each car's place, from 1; cars already out keep the last ones.
    pub position: Vec<u32>,
    /// The lap each car next stopped at the end of; 0 where it never did.
    pub next_stop: Vec<u32>,
    /// How many more times each car stopped.
    pub stops: Vec<u32>,
    /// Whether the car asked about ran a set for longer than teams have been seen to.
    pub unseen: bool,
}

#[derive(Debug, Clone, Copy)]
struct Now {
    running: bool,
    tyres: Tyres,
    sets: [u32; 3],
    stint: usize,
    /// How far the car sits off its usual pace on this set.
    offset: f64,
    /// What the stop just made costs on the lap about to be run.
    owes: f64,
    stopped: bool,
    freed: bool,
    /// How many times it has changed tyres since the call, by a stop or for nothing under a red
    /// flag: after the first, what was planned before no longer holds.
    changes: u32,
}

/// The working memory of a simulation, kept between futures.
#[derive(Debug, Clone, Default)]
pub struct Workspace {
    cars: Vec<Now>,
    lines: Vec<f64>,
    order: Vec<usize>,
    next: Vec<usize>,
    late: Vec<usize>,
    just_stopped: Vec<bool>,
    ranks: Vec<(u32, f64, usize)>,
    /// How it ended.
    pub ending: Ending,
}

/// What a simulation is played with.
#[derive(Debug, Clone, Copy)]
pub struct Rules<'a> {
    /// The race at the moment of the call.
    pub field: &'a Field,
    /// What teams weigh a stop with.
    pub plan: &'a Plan,
    /// What is believed.
    pub params: &'a Params,
}

/// This future's facts.
#[derive(Debug, Clone, Copy)]
pub struct Facts<'a> {
    /// The pace of cars and tyres.
    pub truth: &'a Truth,
    /// What a clean stop costs here.
    pub stop_s: f64,
    /// Everything else.
    pub luck: &'a Luck,
}

/// Plays one future to the flag, with `call` for car `ours`, into `work.ending`.
pub fn play(rules: Rules, facts: Facts, ours: usize, call: Call, work: &mut Workspace) {
    let mut game = Game {
        rules,
        facts,
        ours,
        call,
        asked: rules.field.lap_of(ours),
        work,
    };
    game.set_up();
    for lap in rules.field.first + 1..=rules.field.laps {
        game.run(lap);
        if lap < rules.field.laps {
            game.call_in(lap);
        }
    }
    game.flag();
}

struct Game<'a, 'w> {
    rules: Rules<'a>,
    facts: Facts<'a>,
    ours: usize,
    call: Call,
    asked: u32,
    work: &'w mut Workspace,
}

impl Game<'_, '_> {
    fn set_up(&mut self) {
        let field = self.rules.field;
        let n = field.len();
        let w = &mut *self.work;
        w.cars.clear();
        w.cars
            .extend(field.cars.iter().enumerate().map(|(i, c)| Now {
                running: c.running,
                tyres: c.tyres,
                sets: c.sets,
                stint: 0,
                offset: self.facts.truth.stint[i],
                owes: 0.0,
                stopped: false,
                freed: false,
                changes: 0,
            }));
        w.lines.clear();
        w.lines.resize((field.laps as usize + 1) * n, f64::INFINITY);
        for (lap, line) in field.lines.iter().enumerate() {
            w.lines[lap * n..(lap + 1) * n].copy_from_slice(line);
        }
        w.just_stopped.clear();
        w.just_stopped
            .extend(field.cars.iter().map(|c| c.stops.contains(&field.first)));
        w.ending.next_stop.clear();
        w.ending.next_stop.resize(n, 0);
        w.ending.stops.clear();
        w.ending.stops.resize(n, 0);
        w.ending.unseen = false;
        w.order.clear();
        w.order.extend((0..n).filter(|&i| field.cars[i].running));
        let from = field.first as usize * n;
        let line = &w.lines[from..from + n];
        w.order.sort_by(|&a, &b| line[a].total_cmp(&line[b]));
    }

    fn line(&self, lap: u32, car: usize) -> f64 {
        self.work.lines[lap as usize * self.rules.field.len() + car]
    }

    fn set_line(&mut self, lap: u32, car: usize, t: f64) {
        let at = lap as usize * self.rules.field.len() + car;
        self.work.lines[at] = t;
    }

    /// Runs one lap for every car that has not yet run it, front to back.
    fn run(&mut self, lap: u32) {
        let order = core::mem::take(&mut self.work.order);
        let mut next = core::mem::take(&mut self.work.next);
        let mut late = core::mem::take(&mut self.work.late);
        next.clear();
        late.clear();
        let mut led = false;
        for &car in &order {
            let start = &self.rules.field.cars[car];
            if start.done >= lap {
                next.push(car); // already run: its time is history
                led = true;
                continue;
            }
            if start.done + 1 == lap
                && let Stopping::Out(seen) = start.stopping
            {
                // It stopped just before the call was asked: the loss is still to come.
                if !seen {
                    self.fit(car, lap - 1, None);
                }
                self.work.cars[car].owes = self.stop_cost(car, start.under);
            }
            if lap >= self.facts.luck.retires[car] {
                self.work.cars[car].running = false;
                continue;
            }
            let (end, slowed) = self.lap(car, lap, led);
            let owes = core::mem::take(&mut self.work.cars[car].owes);
            if owes > 0.0 {
                self.set_line(lap, car, end + owes);
                late.push(car);
                continue;
            }
            led = true;
            self.slot_in(car, lap, end, slowed, &mut next);
        }
        // A car that stopped cannot come out ahead of one that was in front of it and drove on. The
        // safety car's queue crawls and a car alone behind it does not, so its time might say so.
        let drove_on = next.len();
        for &car in &late {
            let started = self.line(lap - 1, car);
            let in_front = next[..drove_on]
                .iter()
                .filter(|&&other| self.line(lap - 1, other) < started)
                .map(|&other| self.line(lap, other))
                .fold(f64::NEG_INFINITY, f64::max);
            let out = self.line(lap, car).max(in_front + HELD_S);
            self.set_line(lap, car, out);
        }
        for &car in &late {
            let t = self.line(lap, car);
            let at = next.partition_point(|&other| self.line(lap, other) <= t);
            next.insert(at, car);
        }
        // History and the simulation meet on one line: put them in one order.
        next.sort_by(|&a, &b| self.line(lap, a).total_cmp(&self.line(lap, b)));
        self.work.next = order;
        self.work.order = next;
        self.work.late = late;
    }

    /// When a car on its own would end the lap, and whether a caution slowed it.
    fn lap(&mut self, car: usize, lap: u32, led: bool) -> (f64, Status) {
        let Facts { truth, luck, .. } = self.facts;
        let now = self.work.cars[car];
        if car == self.ours && truth.outlives(now.tyres.compound, now.tyres.age - 1) {
            self.work.ending.unseen = true;
        }
        let noise = self.rules.params.pace.noise_s * truth.scale().time;
        let free = truth.car(car, lap)
            + truth.tyre(now.tyres.compound, now.tyres.age - 1)
            + now.offset
            + noise * luck.lap[luck.at(lap, car)];
        let mut clock = self.line(lap - 1, car);
        let mut left = free;
        let mut slowed = Status::Green;
        for &Slowed {
            from,
            to,
            status,
            picked_up,
        } in &luck.cautions
        {
            if to <= clock {
                continue;
            }
            if from >= clock + left {
                break;
            }
            let odds = &self.rules.params.cautions;
            let factor = match status {
                Status::Vsc => odds.vsc.lap_factor,
                _ if led || clock.max(from) < picked_up => CATCHING,
                _ => odds.sc.lap_factor,
            };
            let factor = factor.clamp(1.2, 2.0);
            let before = (from - clock).max(0.0);
            clock += before;
            left -= before;
            slowed = status;
            let inside = (to - clock) / factor;
            if inside >= left {
                clock += left * factor;
                left = 0.0;
                break;
            }
            clock = to;
            left -= inside;
        }
        // The call is asked mid-lap: a car not yet over the line crosses it after now.
        ((clock + left).max(self.rules.field.now), slowed)
    }

    /// Puts a car that ran its lap without stopping into the order, held up or passing.
    fn slot_in(&mut self, car: usize, lap: u32, free: f64, slowed: Status, next: &mut Vec<usize>) {
        let luck = self.facts.luck;
        let behind_sc = matches!(slowed, Status::Sc | Status::Red);
        let hold = if behind_sc { QUEUE_S } else { HELD_S };
        let mut t = free;
        let mut at = next.len();
        while at > 0 {
            let other = next[at - 1];
            let theirs = self.line(lap, other);
            let gap = self.line(lap - 1, car) - self.line(lap - 1, other);
            let history = self.rules.field.cars[other].done >= lap;
            let passes = slowed == Status::Green && gap <= CLOSE_S && !history && {
                let advantage = self.clear_air(other) - self.clear_air(car);
                let field = &self.rules.params.field;
                let odds = field.pass_ease + field.pass_bite * advantage.clamp(-3.0, 3.0);
                happens(luck.pass[luck.at(lap, car)], odds)
            };
            if passes {
                // The passed car loses the time, so nobody laps faster than their own pace.
                if theirs < t + HELD_S {
                    self.set_line(lap, other, t + HELD_S);
                }
                at -= 1;
                continue;
            }
            t = t.max(theirs + hold);
            break;
        }
        // Passed cars pushed back may now sit on the ones that followed them.
        self.set_line(lap, car, t);
        next.insert(at, car);
        for i in at + 1..next.len() {
            let ahead = self.line(lap, next[i - 1]) + HELD_S;
            if self.line(lap, next[i]) < ahead {
                self.set_line(lap, next[i], ahead);
            }
        }
    }

    /// A car's pace now on a 90 s lap, less what all cars share.
    fn clear_air(&self, car: usize) -> f64 {
        let truth = self.facts.truth;
        let now = &self.work.cars[car];
        let tyres = truth.tyre(now.tyres.compound, now.tyres.age - 1);
        (truth.car(car, 0) + tyres + now.offset) / truth.scale().time
    }

    /// Ends the lap in every pit wall: who stops, and for what.
    fn call_in(&mut self, lap: u32) {
        let mut stopped = core::mem::take(&mut self.work.just_stopped);
        let order = core::mem::take(&mut self.work.order);
        for &car in &order {
            let start = &self.rules.field.cars[car];
            if start.done >= lap {
                // Before the call: history, but a rival may answer it.
                self.work.cars[car].stopped = start.stops.contains(&lap);
                continue;
            }
            let status = self
                .facts
                .luck
                .status(self.line(lap, car) - seconds(ENTRY_MS));
            let choice = self.choose(car, lap, status, &stopped, &order);
            let mut now = self.work.cars[car];
            now.stopped = choice.is_some();
            now.tyres.age += 1;
            self.work.cars[car] = now;
            if let Some(tyre) = choice {
                self.work.cars[car].owes = self.stop_cost(car, status);
                self.fit(car, lap, tyre);
                if self.work.ending.next_stop[car] == 0 {
                    self.work.ending.next_stop[car] = lap;
                }
                self.work.ending.stops[car] += 1;
                self.work.cars[car].changes += 1;
            } else if status == Status::Red && !now.freed {
                // Under a red flag every car changes tyres while it waits.
                self.work.cars[car].freed = true;
                self.work.cars[car].changes += 1;
                self.fit(car, lap, None);
            } else if status != Status::Red {
                self.work.cars[car].freed = false;
            }
        }
        for &car in &order {
            stopped[car] = self.work.cars[car].stopped;
        }
        self.work.order = order;
        self.work.just_stopped = stopped;
    }

    /// Whether this car stops at the end of this lap: `Some(None)` leaves the tyre to the plan.
    #[allow(clippy::option_option)] // outside: stops or not; inside: for a named tyre or not
    fn choose(
        &self,
        car: usize,
        lap: u32,
        status: Status,
        stopped: &[bool],
        order: &[usize],
    ) -> Option<Option<usize>> {
        let start = &self.rules.field.cars[car];
        if start.done + 1 == lap && start.stopping == Stopping::Entering {
            return Some(None);
        }
        if status == Status::Red {
            return None;
        }
        let Now { tyres, changes, .. } = self.work.cars[car];
        let left = (self.rules.field.laps - lap) as usize;
        let gain = self.rules.plan.gain(tyres, left, status);
        let asked = car == self.ours;
        match self.call {
            Call::Pit(tyre) if asked && lap == self.asked => return Some(Some(tyre)),
            Call::WaitUntil(until, tyre) if asked && lap == until && changes == 0 => {
                return Some(Some(tyre));
            }
            _ => {}
        }
        if gain > MUST_S {
            return Some(None);
        }
        let pays = (gain > 0.0).then_some(None);
        if asked && self.call != Call::Usual {
            return match self.call {
                Call::Stay | Call::WaitUntil(..) if lap == self.asked => None,
                Call::WaitUntil(..) if changes > 0 => pays,
                Call::WaitUntil(until, _) if lap < until && status == Status::Green => None,
                _ => pays,
            };
        }
        let p = &self.rules.params.policy;
        let mut seen = Weighed {
            gain: gain.clamp(-GAIN_CAP_S, GAIN_CAP_S),
            caution: status != Status::Green,
            cover: false,
            traffic: 0.0,
            age: f64::from(tyres.age) / f64::from(self.rules.field.laps),
            run: f64::from(lap) / f64::from(self.rules.field.laps),
        };
        // Most laps are nowhere near a stop: skip looking around on those.
        if seen.odds(p) + p.cover.abs() + 3.0 * p.traffic.abs() < -12.0 {
            return None;
        }
        let line = |i: usize| self.line(lap - 1, i);
        let loss = self.rules.plan.stop_s(status);
        (seen.cover, seen.traffic) = around(car, order, line, stopped, loss);
        let luck = self.facts.luck;
        happens(luck.call[luck.at(lap, car)], seen.odds(p)).then_some(None)
    }

    /// Fits new tyres at the end of `lap`.
    fn fit(&mut self, car: usize, lap: u32, tyre: Option<usize>) {
        let left = (self.rules.field.laps - lap) as usize;
        let now = &mut self.work.cars[car];
        let old = now.tyres;
        let to = tyre.unwrap_or_else(|| {
            let (to, _) = self
                .rules
                .plan
                .best_tyre(left, old.owed, old.compound, old.new);
            to
        });
        let new = now.sets[to] > 0;
        now.sets[to] = now.sets[to].saturating_sub(1);
        now.tyres = Tyres {
            compound: to,
            age: 1 + if new { 0 } else { crate::plan::USED_SET_AGE },
            owed: old.owed.after(old.compound, to),
            new: now.sets.map(|n| n > 0),
        };
        let draw = self.facts.luck.stint[car * STINTS + now.stint.min(STINTS - 1)];
        now.offset = draw * self.rules.params.pace.stint_s * self.facts.truth.scale().time;
        now.stint += 1;
    }

    fn stop_cost(&self, car: usize, status: Status) -> f64 {
        let stop = &self.rules.params.stop;
        let at = car * STINTS + self.work.cars[car].stint.min(STINTS - 1);
        let clean = self.facts.stop_s + stop.spread_s * self.facts.luck.stop[at];
        let share = [1.0, stop.under_sc, stop.under_vsc][slow(status)];
        share * clean.max(10.0) + self.facts.luck.slow_stop[at]
    }

    /// The flag falls for the winner, and every other car stops at its next line.
    fn flag(&mut self) {
        let (n, laps) = (self.rules.field.len(), self.rules.field.laps);
        let won = (0..n)
            .map(|car| self.line(laps, car))
            .fold(f64::INFINITY, f64::min);
        let mut ranks = core::mem::take(&mut self.work.ranks);
        ranks.clear();
        ranks.extend((0..n).map(|car| {
            let mut done = 0;
            let mut last = f64::INFINITY;
            for lap in (1..=laps).rev() {
                let t = self.line(lap, car);
                if t.is_finite() {
                    (done, last) = (lap, t);
                    // Back to the first line crossed once the race was won.
                    if lap == 1 || self.line(lap - 1, car) < won {
                        break;
                    }
                }
            }
            (laps - done, last, car)
        }));
        ranks.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.total_cmp(&b.1)).then(a.2.cmp(&b.2)));
        let position = &mut self.work.ending.position;
        position.clear();
        position.resize(n, 0);
        for (place, &(_, _, car)) in (1..).zip(&ranks) {
            position[car] = place;
        }
        self.work.ranks = ranks;
    }
}

/// One stop as a pit wall weighs it.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Weighed {
    /// Seconds the stop gains in clear air, capped at [`GAIN_CAP_S`] either way.
    pub gain: f64,
    /// Whether the race is slowed, and the stop cheaper.
    pub caution: bool,
    /// Whether a rival within reach has just stopped.
    pub cover: bool,
    /// How many cars the stop would drop it just behind.
    pub traffic: f64,
    /// The share of the race the tyres will have done.
    pub age: f64,
    /// The share of the race that will have been run.
    pub run: f64,
}

impl Weighed {
    /// The log-odds that a team stops.
    #[must_use]
    pub fn odds(&self, p: &Policy) -> f64 {
        let flag = |on: bool, worth: f64| if on { worth } else { 0.0 };
        p.base
            + p.gain * self.gain
            + flag(self.caution, p.caution)
            + flag(self.cover, p.cover)
            + p.traffic * self.traffic
            + p.age * self.age
            + p.run * self.run
    }
}

/// What a pit wall sees around its car: whether a rival within reach has just stopped, and how
/// many cars a stop would drop it just behind.
pub fn around(
    car: usize,
    order: &[usize],
    line: impl Fn(usize) -> f64,
    stopped: &[bool],
    loss: f64,
) -> (bool, f64) {
    let mine = line(car);
    let (mut cover, mut traffic) = (false, 0.0);
    for &other in order {
        if other == car {
            continue;
        }
        let gap = line(other) - mine;
        cover |= stopped[other] && gap.abs() < DUEL_S;
        if (0.0..TRAFFIC_S).contains(&(mine + loss - line(other))) {
            traffic += 1.0;
        }
    }
    (cover, traffic)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{pace, sample, seen, state};
    use proptest::prelude::*;

    /// The race of [`sample`] from the end of a lap on, ready to play.
    struct Table {
        params: Params,
        field: Field,
        plan: Plan,
        truth: Truth,
        luck: Luck,
        work: Workspace,
    }

    impl Table {
        fn new(lap: u32, seed: u64, change: impl Fn(&mut Params)) -> Self {
            let race = sample::race(3);
            let mut params = sample::params();
            let now = seen::at(&race, state::deadline(&race, 1, lap).unwrap());
            let pace = pace::learn(&race, &now, &params).unwrap();
            change(&mut params);
            let field = Field::new(&race, &now, &params).unwrap();
            let truth = pace.best();
            let mut luck = Luck::default();
            luck.draw(&field, &truth, &params, &mut Chance::new(seed, 1));
            Self {
                plan: Plan::new(&truth, &params, race.laps),
                params,
                field,
                truth,
                luck,
                work: Workspace::default(),
            }
        }

        fn play(&mut self, car: usize, call: Call) -> Ending {
            let rules = Rules {
                field: &self.field,
                plan: &self.plan,
                params: &self.params,
            };
            let facts = Facts {
                truth: &self.truth,
                stop_s: 22.0,
                luck: &self.luck,
            };
            play(rules, facts, car, call, &mut self.work);
            self.work.ending.clone()
        }

        fn line(&self, lap: u32, car: usize) -> f64 {
            self.work.lines[lap as usize * self.field.len() + car]
        }
    }

    /// No chance at all: no cautions, breakdowns, slow stops or noise.
    fn quiet(params: &mut Params) {
        for kind in [
            &mut params.cautions.sc,
            &mut params.cautions.vsc,
            &mut params.cautions.red,
        ] {
            kind.per_lap = 0.0;
        }
        params.field.retire_per_lap = 0.0;
        params.stop.slow_share = 0.0;
        params.stop.spread_s = 0.0;
        params.pace.noise_s = 1e-3;
        params.pace.stint_s = 1e-3;
    }

    #[test]
    fn a_stop_costs_its_loss_and_buys_fresh_tyres() {
        let mut table = Table::new(12, 1, quiet);
        table.play(0, Call::Stay);
        let stayed = table.line(13, 0);
        table.play(0, Call::Pit(2));
        let out = table.line(13, 0) - stayed;
        let fresh = table.truth.tyre(1, 12) - table.truth.tyre(2, 0);
        // The set now on the car sits a little off its usual; the next one starts level.
        let off = table.truth.stint[0];
        assert!(
            (out - (22.0 - fresh - off)).abs() < 0.05,
            "{out} {fresh} {off}"
        );
    }

    #[test]
    fn waiting_until_a_lap_stops_on_that_lap() {
        let mut table = Table::new(12, 1, quiet);
        let ending = table.play(0, Call::WaitUntil(16, 2));
        assert_eq!(ending.next_stop[0], 16);
        assert!(table.play(0, Call::Stay).next_stop[0] > 12);
        assert_eq!(table.play(0, Call::Pit(2)).next_stop[0], 12);
    }

    #[test]
    fn a_planned_stop_is_dropped_once_a_red_flag_has_given_new_tyres() {
        // Nobody who was handed fresh tyres for nothing comes in three laps later because the plan
        // of an hour ago said so.
        let mut table = Table::new(12, 1, quiet);
        let from = table.line_now() + 100.0;
        table.luck.cautions = vec![Slowed {
            from,
            to: from + 150.0,
            status: Status::Red,
            picked_up: from + 80.0,
        }];
        let ending = table.play(0, Call::WaitUntil(17, 2));
        assert_ne!(ending.next_stop[0], 17, "{ending:?}");
    }

    #[test]
    fn with_no_new_set_left_a_used_one_goes_on() {
        let mut table = Table::new(12, 1, quiet);
        assert_eq!(
            table.field.cars[0].sets,
            [1, 0, 2],
            "it started on its new mediums"
        );
        table.play(0, Call::Pit(1));
        let used = table.line(13, 0);
        table.field.cars[0].sets[1] = 1;
        table.play(0, Call::Pit(1));
        let worn = table.truth.tyre(1, crate::plan::USED_SET_AGE) - table.truth.tyre(1, 0);
        assert!((used - table.line(13, 0) - worn).abs() < 1e-6);
    }

    /// The gap between the first and tenth car, as a share of a lap, with the race slowed.
    fn squeeze(status: Status) -> (f64, f64) {
        let mut table = Table::new(12, 1, quiet);
        let from = table.line_now() + 30.0;
        table.luck.cautions = vec![Slowed {
            from,
            to: from + 600.0,
            status,
            picked_up: from + 80.0,
        }];
        table.params.policy.base = -50.0; // nobody stops, to see the queue alone
        table.play(0, Call::Usual);
        let gap = |lap| {
            let mut line: Vec<f64> = (0..20).map(|car| table.line(lap, car)).collect();
            line.sort_by(f64::total_cmp);
            line[9] - line[0]
        };
        (gap(12), gap(16))
    }

    impl Table {
        fn line_now(&self) -> f64 {
            self.field.now
        }
    }

    #[test]
    fn the_safety_car_closes_the_field_and_a_virtual_one_does_not() {
        let (before, after) = squeeze(Status::Sc);
        assert!(after < 9.0 && after < 0.8 * before, "{before} {after}");
        let (before, after) = squeeze(Status::Vsc);
        assert!(after > 0.95 * before, "{before} {after}");
    }

    #[test]
    fn nobody_jumps_the_safety_cars_queue_by_stopping() {
        // Silverstone 2026: Antonelli, ninth in the queue two laps from the end, came out of the
        // pits first, because the queue crawls and a car alone behind it does not.
        for ours in 0..20 {
            let mut table = Table::new(12, 1, quiet);
            let from = table.line_now() - 200.0;
            table.luck.cautions = vec![Slowed {
                from,
                to: from + 900.0,
                status: Status::Sc,
                picked_up: from + 80.0,
            }];
            table.params.cautions.sc.lap_factor = 1.6;
            table.params.policy.base = -50.0;
            table.play(ours, Call::Pit(2));
            let ahead = |lap, car: usize| table.line(lap, car) < table.line(lap, ours);
            let jumped = (0..20).find(|&car| ahead(12, car) && !ahead(13, car));
            assert_eq!(jumped, None, "car {ours} stopped and came out ahead");
        }
    }

    /// The field as it stood at a moment around the first car's own stop, at the end of lap 25.
    fn around_a_stop(after_line_ms: i64, status: Status, params: &Params) -> Field {
        let mut race = sample::race(3);
        let line = race.cars[0].laps[24].end_ms;
        assert!(race.cars[0].laps[24].pit_in);
        race.track.extend([
            crate::race::TrackChange {
                t_ms: line - 60_000,
                status,
            },
            crate::race::TrackChange {
                t_ms: line + 5_000,
                status: Status::Green,
            },
        ]);
        Field::new(&race, &seen::at(&race, line + after_line_ms), params).unwrap()
    }

    #[test]
    fn a_stop_under_way_does_not_count_as_a_set_fitted_until_it_is() {
        let mut params = sample::params();
        params.rules.sets_needed = 2;
        let owed = |at| {
            around_a_stop(at, Status::Green, &params).cars[0]
                .tyres
                .owed
                .sets
        };
        assert_eq!(owed(-1_000), 1, "in the lane, before the line");
        assert_eq!(owed(1_000), 1, "in the lane, past the line");
        assert_eq!(owed(30_000), 0, "out again");
    }

    #[test]
    fn a_stop_made_behind_the_safety_car_costs_what_it_does_there() {
        let mut table = Table::new(12, 1, quiet);
        let out = |status, table: &mut Table| {
            table.field = around_a_stop(30_000, status, &table.params);
            let truth = &table.truth;
            table
                .luck
                .draw(&table.field, truth, &table.params, &mut Chance::new(1, 1));
            table.play(0, Call::Usual);
            table.line(26, 0)
        };
        let saved = out(Status::Green, &mut table) - out(Status::Sc, &mut table);
        assert!((saved - 0.3 * 22.0).abs() < 0.01, "{saved}");
    }

    #[test]
    fn no_car_runs_a_set_past_the_rules_limit() {
        for call in [Call::Stay, Call::WaitUntil(40, 2), Call::Usual] {
            let mut table = Table::new(12, 1, |p| {
                quiet(p);
                p.rules.max_laps_on_a_set = 20;
                p.policy.base = -50.0;
            });
            let ending = table.play(0, call);
            for car in 0..20 {
                assert!(
                    ending.next_stop[car] <= 20,
                    "{call:?} car {car}: {ending:?}"
                );
                assert!(ending.stops[car] >= 2, "{call:?} car {car}: {ending:?}");
            }
        }
    }

    #[test]
    fn a_named_tyre_goes_on_even_on_the_last_lap_the_rules_allow() {
        let mut table = Table::new(20, 1, |p| {
            quiet(p);
            p.rules.max_laps_on_a_set = 20;
        });
        for (call, tyre) in [
            (Call::Pit(0), 0),
            (Call::Pit(2), 2),
            (Call::WaitUntil(20, 0), 0),
        ] {
            table.luck.retires[0] = 22; // so that the tyres it left with are the last ones seen
            table.play(0, call);
            assert_eq!(table.work.cars[0].tyres.compound, tyre, "{call:?}");
        }
    }

    #[test]
    fn a_race_that_asks_for_two_stops_gets_them() {
        let mut table = Table::new(12, 1, |p| {
            quiet(p);
            p.rules.sets_needed = 3;
            p.policy.base = -50.0;
        });
        let ending = table.play(0, Call::Stay);
        assert!(ending.stops.iter().all(|&n| n >= 2), "{ending:?}");
    }

    #[test]
    fn a_car_that_breaks_down_finishes_behind_all_that_run() {
        let mut table = Table::new(12, 1, quiet);
        table.luck.retires[0] = 20;
        let ending = table.play(0, Call::Stay);
        assert_eq!(ending.position[0], 20);
        assert!(table.line(19, 0).is_finite() && table.line(20, 0).is_infinite());
    }

    #[test]
    fn a_stop_draws_an_answer_from_the_rival_behind() {
        // The same luck with and without the stop: what changes among the others is the answer.
        let changed = (0..60).any(|seed| {
            let mut table = Table::new(20, seed, |p| p.policy.cover = 6.0);
            let stayed = table.play(3, Call::Stay).next_stop;
            let stopped = table.play(3, Call::Pit(2)).next_stop;
            (0..20).any(|car| car != 3 && stayed[car] != stopped[car])
        });
        assert!(changed, "no rival ever reacted");
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(200))]

        #[test]
        fn positions_are_always_a_reordering_of_the_field(
            seed in any::<u64>(), lap in 8_u32..50, car in 0_usize..20, call in 0_usize..4,
        ) {
            let mut table = Table::new(lap, seed, |_| {});
            let call = [Call::Stay, Call::Pit(0), Call::Pit(1), Call::Pit(2)][call];
            let mut seen = table.play(car, call).position;
            seen.sort_unstable();
            prop_assert_eq!(seen, (1..=20).collect::<Vec<u32>>());
        }

        #[test]
        fn no_lap_beats_what_the_car_and_its_best_tyres_can_do(
            seed in any::<u64>(), lap in 8_u32..40, car in 0_usize..20,
        ) {
            let mut table = Table::new(lap, seed, |p| {
                p.pace.noise_s = 1e-3;
                p.pace.stint_s = 1e-3;
            });
            table.play(car, Call::Stay);
            for i in 0..20 {
                for n in table.field.lap_of(i) + 1..=sample::LAPS {
                    let took = table.line(n, i) - table.line(n - 1, i);
                    let tyres = (0..3).map(|c| table.truth.tyre(c, 0)).fold(9.0, f64::min);
                    let best = table.truth.car(i, n) + tyres + table.truth.stint[i].min(0.0) - 0.05;
                    if took.is_finite() {
                        prop_assert!(took >= best, "car {} lap {}: {} under {}", i, n, took, best);
                    }
                }
            }
        }

        #[test]
        fn every_car_that_finishes_has_raced_two_compounds(seed in any::<u64>()) {
            // Before any stop, and with teams that hardly ever choose to make one.
            let mut table = Table::new(12, seed, |p| p.policy.base = -9.0);
            table.luck.retires.fill(u32::MAX);
            table.luck.cautions.clear();
            let ending = table.play(0, Call::Stay);
            for i in 0..20 {
                prop_assert!(ending.stops[i] >= 1, "car {} never stopped", i);
                prop_assert!(!table.work.cars[i].tyres.owed.compound);
            }
        }

        #[test]
        fn the_same_luck_gives_the_same_race(seed in any::<u64>()) {
            let mut table = Table::new(15, seed, |_| {});
            let first = table.play(2, Call::Stay);
            table.play(2, Call::Pit(0));
            prop_assert_eq!(first, table.play(2, Call::Stay));
        }
    }
}
