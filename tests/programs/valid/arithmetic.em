// Integer arithmetic, precedence and C-style truncating division.
fn main() {
    print(1 + 2 * 3);
    print((1 + 2) * 3);
    print(10 - 4 - 3);
    print(100 / 7, 100 % 7);
    print(-7 / 2, -7 % 2);
    print(7 / -2, 7 % -2);
    print(-(3 - 10));
    print(2 * 3 + 4 * 5 - 6 / 2);
    print(1_000_000 * 1_000_000);
}
