// String literals, escapes and string variables.
fn banner(title: string) -> string {
    print("==", title, "==");
    return title;
}

fn main() {
    let s = "hello";
    let t: string = "world";
    print(s, t);
    s = "goodbye";
    print(s);
    print("tab:\tend");
    print("quote: \"ember\" and backslash: \\");
    print("two\nlines");
    let empty: string;
    print("[", empty, "]");
    print(banner("done"));
    print();
    print("unicode: é ✓");
}
