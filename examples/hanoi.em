// Towers of Hanoi: recursion with string parameters.
fn hanoi(n: int, from: string, to: string, via: string) -> int {
    if n == 0 { return 0; }
    let moves = hanoi(n - 1, from, via, to);
    print("move disk", n, "from", from, "to", to);
    return moves + 1 + hanoi(n - 1, via, to, from);
}

fn main() {
    let total = hanoi(3, "A", "C", "B");
    print("total moves:", total);
}
