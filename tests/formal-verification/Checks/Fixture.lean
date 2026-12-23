import Checks.Policy
import NeoPrism.Generated.Fixture

open fixture

-- Check the interface without specifying the behavior of either function.
example : Option Actor → Aeneas.Std.Result Bool := eligible
example : State → Action → Option Actor →
    Aeneas.Std.Result (Aeneas.Std.core.result.Result State Error) := transition

run_cmd do
  Checks.checkDefinition ``fixture.eligible
  Checks.checkDefinition ``fixture.transition
