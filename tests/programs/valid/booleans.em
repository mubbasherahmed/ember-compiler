// Boolean operators, comparisons and short-circuit evaluation.
fn noisy(label: string, v: bool) -> bool {
    print("eval", label);
    return v;
}

fn main() {
    print(true && false, true || false, !true);
    print(1 < 2, 2 <= 2, 3 > 4, 4 >= 5, 5 == 5, 5 != 5);
    print(true == true, false != true);
    let r1 = noisy("a", false) && noisy("b", true);
    print(r1);
    let r2 = noisy("c", true) || noisy("d", false);
    print(r2);
    let r3 = noisy("e", true) && noisy("f", false) || noisy("g", true);
    print(r3);
    print(!(1 > 2) && (3 > 2 || 1 / 1 == 0));
}
