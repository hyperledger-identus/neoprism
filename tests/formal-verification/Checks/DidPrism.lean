import NeoPrism.Generated.DidPrism

open identus_did_prism.utils.paging

-- Check the imported method, not the arithmetic it implements.
example {T : Type} : Paginated T → Aeneas.Std.Result Aeneas.Std.U32 := Paginated.total_pages

run_cmd do
  let fn := ``Paginated.total_pages
  let some (.defnInfo _) := (← Lean.getEnv).find? fn
    | throwError "{fn} is not a definition"
