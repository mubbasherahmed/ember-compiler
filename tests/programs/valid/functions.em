// Functions: recursion, mutual recursion, void functions, early return.
fn fact(n: int) -> int {
    if n <= 1 { return 1; }
    return n * fact(n - 1);
}

fn is_even(n: int) -> bool {
    if n == 0 { return true; }
    return is_odd(n - 1);
}

fn is_odd(n: int) -> bool {
    if n == 0 { return false; }
    return is_even(n - 1);
}

fn ackermann(m: int, n: int) -> int {
    if m == 0 { return n + 1; }
    if n == 0 { return ackermann(m - 1, 1); }
    return ackermann(m - 1, ackermann(m, n - 1));
}

fn greet(name: string, times: int) {
    for i in 0..times {
        if i == 2 { return; }
        print("hello", name);
    }
}

fn gcd(a: int, b: int) -> int {
    while b != 0 {
        let t = a % b;
        a = b;          // parameters are mutable local copies
        b = t;
    }
    return a;
}

fn main() {
    print(fact(10), fact(20));
    print(is_even(10), is_odd(7), is_even(7));
    print(ackermann(2, 3), ackermann(3, 3));
    greet("ember", 5);
    let x = 84;
    print(gcd(x, 36), x);
    print(fact(fact(3)));
}
