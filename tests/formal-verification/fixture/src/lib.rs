// Aeneas follows the declaration, not re-exports. Keep the Lean name fixture.Error.
include!("error.rs");

#[derive(Debug, PartialEq)]
pub enum State {
    Locked,
    Unlocked,
}

pub enum Action {
    Lock,
    Unlock,
}

pub struct Actor {
    pub authorized: bool,
}

fn eligible(actor: Option<&Actor>) -> bool {
    match actor {
        Some(actor) => actor.authorized,
        None => false,
    }
}

pub fn transition(state: State, action: Action, actor: Option<&Actor>) -> Result<State, Error> {
    if !eligible(actor) {
        return Err(Error::Unauthorized);
    }

    match (state, action) {
        (State::Unlocked, Action::Lock) => Ok(State::Locked),
        (State::Locked, Action::Unlock) => Ok(State::Unlocked),
        (State::Locked, Action::Lock) | (State::Unlocked, Action::Unlock) => Err(Error::InvalidTransition),
    }
}

#[cfg(test)]
mod tests {
    use super::Action::*;
    use super::Error::*;
    use super::State::*;
    use super::{Actor, transition};

    #[test]
    fn authorization_precedes_transition_validation() {
        let denied = Actor { authorized: false };
        for actor in [None, Some(&denied)] {
            assert_eq!(transition(Locked, Lock, actor), Err(Unauthorized));
            assert_eq!(transition(Locked, Unlock, actor), Err(Unauthorized));
            assert_eq!(transition(Unlocked, Lock, actor), Err(Unauthorized));
            assert_eq!(transition(Unlocked, Unlock, actor), Err(Unauthorized));
        }
    }

    #[test]
    fn authorized_actors_cannot_repeat_an_action() {
        let actor = Some(&Actor { authorized: true });
        assert_eq!(transition(Locked, Lock, actor), Err(InvalidTransition));
        assert_eq!(transition(Unlocked, Unlock, actor), Err(InvalidTransition));
    }

    #[test]
    fn authorized_actors_can_change_the_lock() {
        let actor = Some(&Actor { authorized: true });
        assert_eq!(transition(Unlocked, Lock, actor), Ok(Locked));
        assert_eq!(transition(Locked, Unlock, actor), Ok(Unlocked));
    }
}
