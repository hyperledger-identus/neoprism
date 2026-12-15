import Prism.Spec.Rotation

namespace Prism.Rotation.Examples

def sole : State := ⟨7, [⟨0, 11, .master, 1, none⟩]⟩
def rotate : List Action := [.remove 0, .add 1 13 .master]
def rotated : State := ⟨8, [⟨1, 13, .master, 3, none⟩, ⟨0, 11, .master, 1, some 3⟩]⟩

def withIssuers (n : Nat) : State :=
  { sole with keys := sole.keys ++ (List.range n).map fun i => ⟨i+2, 20+i, .issuing, 1, none⟩ }

def rejects (actions : List Action) : Bool :=
  step .retained sole actions 3 8 50 == (false, sole)

def signed (signer key : Nat) (prev := 7) (actions := rotate) : Bool × State :=
  published .method (fun k op sig => k == key && op.did == 5 && sig == 9)
    5 sole signer ⟨5, prev, actions⟩ 9 3 8

def examples : List (String × Bool) := [
  ("valid_rotation", step .retained sole rotate 3 8 50 == (true, rotated)),
  ("non_master", rejects [.remove 0, .add 1 13 .issuing]),
  ("reserved_id", rejects [.remove 0, .add 0 13 .master]),
  ("duplicate_add", rejects [.add 1 13 .master, .add 1 14 .master]),
  ("double_remove", rejects [.remove 0, .remove 0]),
  ("add_then_remove", step .retained sole [.add 1 13 .issuing, .remove 1] 3 8 50 ==
    (true, ⟨8, ⟨1, 13, .issuing, 3, some 3⟩ :: sole.keys⟩)),
  ("late_failure", rejects (rotate ++ [.remove 2])),
  ("v1_accepts_50_retained", (step .retained (withIssuers 48) rotate 3 8 50).1),
  ("method_accepts_50_active", (step .method (withIssuers 49) rotate 3 8 50).1),
  ("v1_rejects_51_retained", step .retained (withIssuers 49) rotate 3 8 50 == (false, withIssuers 49)),
  ("method_rejects_51_active", step .method (withIssuers 49) [.add 1 13 .master] 3 8 50 ==
    (false, withIssuers 49)),
  ("outgoing_signer", signed 0 11 == (true, rotated)),
  ("no_self_authorization", signed 1 13 == (false, sole)),
  ("wrong_signature", signed 0 13 == (false, sole)),
  ("wrong_head", signed 0 11 6 == (false, sole)),
  ("empty_input", signed 0 11 7 [] == (false, sole))
]

#guard examples.all Prod.snd
#eval IO.println (String.intercalate "\n" (examples.map Prod.fst))

end Prism.Rotation.Examples
