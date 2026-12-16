import Prism.Spec.History

namespace Prism.Rotation.HistoryExamples

def initial : State := ⟨7, [⟨0, 11, .master, 1, none⟩]⟩
def rotated : State := ⟨9, [⟨1, 13, .master, 3, none⟩, ⟨0, 11, .master, 1, some 3⟩]⟩

def batches : List Batch := [
  ⟨[.remove 0, .add 1 13 .master, .remove 2], 2, 8⟩,
  ⟨[.remove 0, .add 1 13 .master], 3, 9⟩,
  ⟨[.add 0 14 .master], 4, 10⟩,
  ⟨[.remove 1, .add 2 15 .master], 5, 11⟩
]

-- A late conflict must not spend ID 1. Reusing the now-revoked ID 0
-- must fail. Only the active policy allows the third retained record.
#guard history .retained 2 initial batches == ([false, true, false, false], rotated)
#guard history .method 2 initial batches == ([false, true, false, true],
  ⟨11, [⟨2, 15, .master, 5, none⟩, ⟨1, 13, .master, 3, some 5⟩, ⟨0, 11, .master, 1, some 3⟩]⟩)
#eval IO.println "reject_then_rotate: retained F T F F; active F T F T"

end Prism.Rotation.HistoryExamples
