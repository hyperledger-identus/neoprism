//! Key-only V1 transition after authorization, parsing and ID interning.
//! Each ID has one stable slot throughout a batch, including absent and revoked keys.
//! K and T are borrowed key material and metadata in the processor.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Record<K, T> {
    pub key: K,
    pub master: bool,
    pub added: T,
    pub revoked: Option<T>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct State<K, T, H> {
    pub head: H,
    pub keys: Vec<Option<Record<K, T>>>,
}

#[derive(Clone, Copy)]
pub(crate) enum Action<K> {
    Add(usize, K, bool),
    Remove(usize),
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum Conflict {
    Duplicate(usize),
    Missing(usize),
    Revoked(usize),
    NoMaster,
    TooMany(usize),
}

fn apply<K: Copy, T: Copy>(keys: &mut [Option<Record<K, T>>], action: Action<K>, now: T) -> Result<(), Conflict> {
    match action {
        Action::Add(id, key, master) => {
            let Some(slot) = keys.get_mut(id) else {
                return Err(Conflict::Missing(id));
            };
            if slot.is_some() {
                return Err(Conflict::Duplicate(id));
            }
            *slot = Some(Record {
                key,
                master,
                added: now,
                revoked: None,
            });
        }
        Action::Remove(id) => {
            let Some(Some(record)) = keys.get_mut(id) else {
                return Err(Conflict::Missing(id));
            };
            if record.revoked.is_some() {
                return Err(Conflict::Revoked(id));
            }
            record.revoked = Some(now);
        }
    }
    Ok(())
}

pub(crate) fn update<K: Copy, T: Copy, H: Copy>(
    mut candidate: State<K, T, H>,
    actions: &[Action<K>],
    now: T,
    next: H,
    limit: usize,
) -> Result<State<K, T, H>, Conflict> {
    candidate.head = next;
    let mut i = 0;
    while i < actions.len() {
        apply(&mut candidate.keys, actions[i], now)?;
        i += 1;
    }

    // Validate only the final candidate. V1 counts retained records, not just live keys.
    validate(&candidate.keys, limit)?;
    Ok(candidate)
}

fn validate<K: Copy, T: Copy>(keys: &[Option<Record<K, T>>], limit: usize) -> Result<(), Conflict> {
    let mut retained = 0;
    let mut live_master = false;
    let mut j = 0;
    while j < keys.len() {
        let slot = keys[j];
        if let Some(record) = slot {
            retained += 1;
            if record.master && record.revoked.is_none() {
                live_master = true;
            }
        }
        j += 1;
    }
    if !live_master {
        return Err(Conflict::NoMaster);
    }
    if retained > limit {
        return Err(Conflict::TooMany(retained));
    }
    Ok(())
}
