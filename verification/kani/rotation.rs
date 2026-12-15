//! ROT.ATOMIC under the V1 retained-count policy. Slots are stable logical IDs.
#[path = "../rotation.rs"]
mod target;

use target::rotation::Action::{Add, Remove};
use target::rotation::{Action, Conflict, Record, State, update};

type Slot = Option<Record<u8, u8>>;
type Keys = [Slot; 4];

fn slot() -> Slot {
    kani::any::<bool>().then_some(Record {
        key: kani::any(),
        master: kani::any(),
        added: kani::any(),
        revoked: kani::any::<bool>().then_some(kani::any()),
    })
}

fn action() -> Action<u8> {
    let id = usize::from(kani::any::<u8>() & 3);
    if kani::any() {
        Add(id, kani::any(), kani::any())
    } else {
        Remove(id)
    }
}

fn counts(keys: Keys) -> (usize, usize) {
    let mut masters = 0;
    let mut retained = 0;
    for key in keys {
        retained += usize::from(key.is_some());
        masters += usize::from(key.is_some_and(|k| k.master && k.revoked.is_none()));
    }
    (masters, retained)
}

// Independent per-ID characterization of Prism.Rotation.applyAction, not a
// second mutable batch processor. Projecting a list onto one ID, the only
// legal nonempty words are R (live), A or AR (vacant). Revoked IDs stay reserved.
fn effects(before: Keys, batch: [Action<u8>; 3], len: usize, now: u8) -> (bool, Keys) {
    let mut legal = true;
    let mut after = before;
    for id in 0..4 {
        let mut add = None;
        let mut remove = false;
        for pos in 0..3 {
            if pos >= len {
                break;
            }
            match batch[pos] {
                Add(i, key, master) if i == id => {
                    legal &= before[id].is_none() && add.is_none() && !remove;
                    add = Some(Record {
                        key,
                        master,
                        added: now,
                        revoked: None,
                    });
                }
                Remove(i) if i == id => {
                    legal &= !remove && (add.is_some() || before[id].is_some_and(|k| k.revoked.is_none()));
                    remove = true;
                }
                _ => {}
            }
        }
        after[id] = add.or(before[id]).map(|k| Record {
            revoked: if remove { Some(now) } else { k.revoked },
            ..k
        });
    }
    (legal, after)
}

#[kani::proof]
fn ordered_batch() {
    let before = [slot(), slot(), slot(), slot()];
    let head: u8 = kani::any();
    let limit = if kani::any() {
        50
    } else {
        usize::from(kani::any::<u8>() & 3) + 1
    };
    let (masters, retained) = counts(before);
    if masters == 0 || retained > limit {
        return;
    }

    let batch = [action(), action(), action()];
    let actions = &batch[..usize::from(kani::any::<u8>() & 3)];
    let now = kani::any();
    let next: u8 = kani::any();
    let (legal, candidate) = effects(before, batch, actions.len(), now);
    let (live, size) = counts(candidate);
    let expected = legal && live > 0 && size <= limit;
    let state = State {
        head,
        keys: before.to_vec(),
    };
    let result = update(state, actions, now, next, limit);
    let accepted = result.is_ok();
    let (observed_head, keys, len) = match result {
        Ok(state) => (
            state.head,
            [state.keys[0], state.keys[1], state.keys[2], state.keys[3]],
            state.keys.len(),
        ),
        Err(_) => (head, before, 4),
    };
    let (final_masters, final_size) = counts(keys);
    let agrees = len == 4
        && accepted == expected
        && observed_head == if expected { next } else { head }
        && keys == if expected { candidate } else { before }
        && final_masters > 0
        && final_size <= limit;

    kani::cover!(expected && actions.is_empty(), "empty decoded batch");
    kani::cover!(
        expected
            && masters == 1
            && matches!(actions, [Remove(i), Add(_, _, true)] if before[*i].is_some_and(|k| k.master)),
        "temporary master gap"
    );
    kani::cover!(
        !legal
            && matches!(actions, [Remove(i), Add(j, _, _)] if i == j && before[*i].is_some_and(|k| k.revoked.is_none())),
        "reuse after removal"
    );
    kani::cover!(
        !legal
            && matches!(actions, [Remove(0), Add(1, _, true), Remove(3)])
            && before[0].is_some_and(|k| k.master && k.revoked.is_none())
            && before[1].is_none()
            && before[3].is_none()
            && retained < limit
            && head != next,
        "late failure"
    );
    kani::cover!(legal && live == 0 && size <= limit, "no final master");
    kani::cover!(legal && live > 0 && size > limit, "retained overflow");
    assert!(agrees, "ROT.ATOMIC state mismatch");
}

// Focus replays on the same traces as the shared Rust witnesses. In
// particular, partial-commit must fail on a *third* action after replacement,
// not merely accept a bad first action. Payloads and metadata remain symbolic.
fn replacement(actions: &[Action<u8>]) -> bool {
    let old = Record {
        key: kani::any(),
        master: true,
        added: kani::any::<u8>(),
        revoked: None,
    };
    let other = Record {
        key: kani::any(),
        master: false,
        ..old
    };
    let before = State {
        head: 7u8,
        keys: [Some(old), None, Some(other), None].to_vec(),
    };
    update(before, actions, kani::any(), 8, 50).is_ok()
}

#[kani::proof]
fn non_master_replacement() {
    let accepted = replacement(&[Remove(0), Add(1, kani::any(), false)]);
    assert!(!accepted, "ROT.ATOMIC replacement mismatch");
}

#[kani::proof]
fn reserved_id() {
    let fresh: bool = kani::any();
    let accepted = replacement(&[Remove(0), Add(usize::from(fresh), kani::any(), true)]);
    assert!(accepted == fresh, "ROT.ATOMIC replacement mismatch");
}

#[kani::proof]
fn late_failure() {
    let present: bool = kani::any();
    let accepted = replacement(&[
        Remove(0),
        Add(1, kani::any(), true),
        Remove(if present { 2 } else { 3 }),
    ]);
    assert!(accepted == present, "ROT.ATOMIC replacement mismatch");
}

#[kani::proof]
fn replace_last_master() {
    let add = Add(1, kani::any(), true);
    let actions = if kani::any() {
        [add, Remove(0)]
    } else {
        [Remove(0), add]
    };
    assert!(replacement(&actions), "ROT.ATOMIC replacement mismatch");
}

// ROT.LIMIT boundary family, not an exhaustive 51-slot search. All initial
// records live; one master at 0, 48 or 49 non-masters, fresh ID 50.
#[kani::proof]
fn retained_boundary() {
    let at_cap: bool = kani::any();
    let old = Record {
        key: 1u8,
        master: true,
        added: 2u8,
        revoked: None,
    };
    let other = Record { master: false, ..old };
    let mut before = [Some(other); 51];
    before[0] = Some(old);
    before[49] = at_cap.then_some(other);
    before[50] = None;

    let key: u8 = kani::any();
    let now: u8 = kani::any();
    let next: u8 = kani::any();
    let state = State {
        head: 7u8,
        keys: before.to_vec(),
    };
    let result = update(state, &[Remove(0), Add(50, key, true)], now, next, 50);
    let agrees = match result {
        Err(Conflict::TooMany(51)) => at_cap,
        Err(_) => false,
        Ok(state) => {
            let mut expected = before;
            expected[0] = Some(Record {
                revoked: Some(now),
                ..old
            });
            expected[50] = Some(Record {
                key,
                master: true,
                added: now,
                revoked: None,
            });
            !at_cap && state.head == next && state.keys.as_slice() == expected
        }
    };
    kani::cover!(!at_cap && agrees, "50 retained accepted");
    kani::cover!(at_cap && agrees, "50 active but 51 retained rejected");
    assert!(agrees, "ROT.LIMIT retained boundary mismatch");
}
