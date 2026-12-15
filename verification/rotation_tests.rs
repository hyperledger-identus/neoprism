use super::rotation::Action::*;
use super::rotation::{Conflict, Record, State, update};

fn initial() -> State<u8, u8, u8> {
    State {
        head: 7,
        keys: vec![
            Some(Record {
                key: 11,
                master: true,
                added: 1,
                revoked: None,
            }),
            None,
            Some(Record {
                key: 12,
                master: false,
                added: 2,
                revoked: None,
            }),
        ],
    }
}

#[test]
fn replace_last_master() {
    let before = initial();
    let after = update(before.clone(), &[Remove(0), Add(1, 13, true)], 3, 8, 50);
    assert_eq!(after.as_ref().map(|_| ()), Ok(()));
    let after = after.unwrap();
    assert_eq!(after.head, 8);
    assert_eq!(
        after.keys,
        vec![
            Some(Record {
                key: 11,
                master: true,
                added: 1,
                revoked: Some(3)
            }),
            Some(Record {
                key: 13,
                master: true,
                added: 3,
                revoked: None
            }),
            before.keys[2],
        ]
    );
}

#[test]
fn non_master_replacement() {
    let after = update(initial(), &[Remove(0), Add(1, 13, false)], 3, 8, 50);
    assert_eq!(after.map(|_| ()), Err(Conflict::NoMaster));
}

#[test]
fn reserved_id() {
    let after = update(initial(), &[Remove(0), Add(0, 13, true)], 3, 8, 50);
    assert_eq!(after.map(|_| ()), Err(Conflict::Duplicate(0)));
}

#[test]
fn late_failure() {
    let mut before = initial();
    before.keys.push(None);
    let after = update(before, &[Remove(0), Add(1, 13, true), Remove(3)], 3, 8, 50);
    assert_eq!(after.map(|_| ()), Err(Conflict::Missing(3)));
}

#[test]
fn ordered_actions() {
    let after = update(initial(), &[Add(1, 13, false), Remove(1)], 3, 8, 50).unwrap();
    assert_eq!(
        after.keys[1],
        Some(Record {
            key: 13,
            master: false,
            added: 3,
            revoked: Some(3)
        })
    );
    assert_eq!(update(after.clone(), &[Remove(1)], 4, 9, 50), Err(Conflict::Revoked(1)));
    assert_eq!(
        update(after, &[Add(1, 14, true)], 4, 9, 50),
        Err(Conflict::Duplicate(1))
    );
    assert_eq!(
        update(initial(), &[Remove(1), Add(1, 13, false)], 3, 8, 50),
        Err(Conflict::Missing(1))
    );
    assert_eq!(
        update(initial(), &[Add(1, 13, true), Add(1, 14, false)], 3, 8, 50),
        Err(Conflict::Duplicate(1))
    );
}

#[test]
fn retained_limit() {
    let mut before = initial();
    before.keys.resize(50, before.keys[2]);
    let batch = [Remove(0), Add(1, 13, true)];
    let after = update(before.clone(), &batch, 3, 8, 50).unwrap();
    assert_eq!(after.keys.len(), 50);
    before.keys.push(before.keys[2]);
    assert_eq!(update(before.clone(), &batch, 3, 8, 50), Err(Conflict::TooMany(51)));
    assert_eq!(
        update(before, &[Add(1, 13, true)], 3, 8, 50),
        Err(Conflict::TooMany(51))
    );
}
