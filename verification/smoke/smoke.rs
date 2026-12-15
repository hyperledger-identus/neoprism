pub fn toggle(value: bool, enabled: bool) -> bool {
    if enabled { !value } else { value }
}
