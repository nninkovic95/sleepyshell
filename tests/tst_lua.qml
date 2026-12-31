import QtTest
import "../services/Lua.js" as Lua

// Text that goes into Lua the shell writes, and reading that Lua back. The \\ in these literals is one backslash in Lua.
TestCase {
    name: "Lua"

    function test_str_data() {
        return [
            { tag: "plain", text: "kitty", lua: "\"kitty\"" },
            { tag: "empty", text: "", lua: "\"\"" },
            { tag: "quote cannot end the string", text: "\") os.exit() --", lua: "\"\\\") os.exit() --\"" },
            { tag: "backslash", text: "a\\", lua: "\"a\\\\\"" },
            { tag: "line ends", text: "a\nb\rc", lua: "\"a\\nb\\rc\"" },
            { tag: "control character before a digit", text: "\u00011", lua: "\"\\0011\"" },
            { tag: "NUL before a digit", text: "\u00005", lua: "\"\\0005\"" },
            { tag: "tab, escape, delete", text: "\t\u001b\u007f", lua: "\"\\009\\027\\127\"" },
            { tag: "other letters stay", text: "čšž \ud83d\ude00 'x'", lua: "\"čšž \ud83d\ude00 'x'\"" }
        ];
    }
    function test_str(row) {
        compare(Lua.str(row.text), row.lua);
        // and it reads back as it was
        compare(Lua.unstr(row.lua.slice(1, -1)), row.text);
        compare(Lua.literal(row.lua), row.text);
    }

    function test_roundTrip_allControlCharacters() {
        let all = "";
        for (let c = 0; c < 128; c++)
            all += String.fromCharCode(c) + "7";
        const written = Lua.str(all);
        verify(!/[\u0000-\u001f\u007f]/.test(written));
        compare(Lua.unstr(written.slice(1, -1)), all);
    }

    function test_unstr_data() {
        return [
            { tag: "named escapes", body: "a\\tb\\n\\r", text: "a\tb\n\r" },
            { tag: "bell and others", body: "\\a\\b\\f\\v", text: "\u0007\b\f\v" },
            { tag: "quotes", body: "\\\"\\'", text: "\"'" },
            { tag: "escaped backslash before n", body: "\\\\n", text: "\\n" },
            { tag: "at most three digits", body: "\\0651", text: "A1" }
        ];
    }
    function test_unstr(row) {
        compare(Lua.unstr(row.body), row.text);
    }

    function test_scan_data() {
        const gap = n => " ".repeat(n);
        return [
            { tag: "line comment", text: "a = 1 -- x \"y\"\nb", clean: "a = 1 " + gap(8) + "\nb", code: "a = 1 " + gap(8) + "\nb" },
            { tag: "comment marks in a string", text: "x = \"-- no\" y", clean: "x = \"-- no\" y", code: "x = \"_____\" y" },
            { tag: "block mark in a string", text: "s = '--[['\nreturn", clean: "s = '--[['\nreturn", code: "s = \"____\"\nreturn" },
            { tag: "quote in a comment", text: "-- don't\nx", clean: gap(8) + "\nx", code: gap(8) + "\nx" },
            { tag: "comment with a level", text: "a --[==[ x ]] y ]==] b", clean: "a " + gap(18) + " b", code: "a " + gap(18) + " b" },
            { tag: "comment over lines", text: "a--[[\n]]b", clean: "a" + gap(7) + "b", code: "a" + gap(7) + "b" },
            { tag: "long string over lines", text: "v = [[end\n]] z", clean: "v = [[end\n]] z", code: "v = \"______\" z" },
            { tag: "long string with a level", text: "[=[a]]--]=] z", clean: "[=[a]]--]=] z", code: "\"_________\" z" },
            { tag: "escaped quote", text: "\"a\\\"b\" c", clean: "\"a\\\"b\" c", code: "\"____\" c" },
            { tag: "backslash before the closing quote", text: "\"a\\\\\" --c", clean: "\"a\\\\\" " + gap(3), code: "\"___\" " + gap(3) },
            { tag: "open comment", text: "x --[[ abc", clean: "x " + gap(8), code: "x " + gap(8) },
            { tag: "open string ends with its line", text: "\"ab\nend", clean: "\"ab\nend", code: "\"_\"\nend" },
            { tag: "lone quote", text: "a \"", clean: "a \"", code: "a _" },
            { tag: "trailing backslash", text: "\"\\", clean: "\"\\", code: "\"\"" }
        ];
    }
    function test_scan(row) {
        const got = Lua.scan(row.text);
        compare(got.clean, row.clean);
        compare(got.code, row.code);
        compare(got.clean.length, row.text.length);
        compare(got.code.length, row.text.length);
    }

    // "\z" and a backslash before a CRLF line end go on in the next line
    function test_scan_overLines() {
        for (const text of ['a = "x\\z\n  y" b()', 'a = "x\\\r\ny" b()'])
            verify(Lua.scan(text).code.endsWith('_" b()'), Lua.scan(text).code);
    }

    function test_literal_data() {
        return [
            { tag: "double quotes", expr: " \"a b\" ", text: "a b" },
            { tag: "single quotes", expr: "'it\\'s'", text: "it's" },
            { tag: "long", expr: "[[a\\nb]]", text: "a\\nb" },
            { tag: "long with a level", expr: "[==[x]]y]==]", text: "x]]y" },
            { tag: "first line end is left out", expr: "[[\n\nx]]", text: "\nx" },
            { tag: "first line end, CRLF", expr: "[[\r\nx]]", text: "x" },
            { tag: "two strings joined", expr: "\"a\" .. \"b\"", text: null },
            { tag: "two strings", expr: "\"a\" \"b\"", text: null },
            { tag: "a name", expr: "terminal", text: null },
            { tag: "a call", expr: "f(\"a\")", text: null },
            { tag: "nothing", expr: "", text: null }
        ];
    }
    function test_literal(row) {
        compare(Lua.literal(row.expr), row.text);
    }

    function test_standsAlone_data() {
        return [
            { tag: "only", text: "f()", alone: true },
            { tag: "between lines", text: "a = 1\nf()\nb = 2", alone: true },
            { tag: "between semicolons", text: "x(); f() ; y()", alone: true },
            { tag: "after a table", text: "t = {} f()", alone: true },
            { tag: "after a string", text: "x = \"or\"\nf()", alone: true },
            { tag: "after a comment that ends in =", text: "x() -- h =\nf()", alone: true },
            { tag: "before a name that starts with or", text: "f()\norder = 1", alone: true },
            { tag: "after a name that ends in return", text: "x = noreturn\nf()", alone: true },
            { tag: "assigned", text: "local h = f()", alone: false },
            { tag: "assigned over a comment", text: "local h = -- c\nf()", alone: false },
            { tag: "returned", text: "return f()", alone: false },
            { tag: "after or", text: "x = a or\nf()", alone: false },
            { tag: "after not", text: "x = not f()", alone: false },
            { tag: "condition", text: "if f() then end", alone: false },
            { tag: "in a list", text: "t = { k, f() }", alone: false },
            { tag: "method after it", text: "f():name()", alone: false },
            { tag: "call after it, next line", text: "f()\n(g)()", alone: false },
            { tag: "called with a string", text: "f() \"s\"", alone: false },
            { tag: "field after it", text: "f().x = 1", alone: false },
            { tag: "index after it", text: "f()[1] = 2", alone: false },
            { tag: "and on the next line", text: "f()\nand x()", alone: false },
            { tag: "joined", text: "f() .. x", alone: false }
        ];
    }
    function test_standsAlone(row) {
        const at = row.text.indexOf("f()");
        compare(Lua.standsAlone(Lua.scan(row.text).code, at, at + 3), row.alone);
    }

    function test_endsInReturn_data() {
        return [
            { tag: "return", text: "x = 1\nreturn x", ends: true },
            { tag: "after blocks", text: "for i = 1, 2 do end\nif a then elseif b then else end\nrepeat until x\nreturn", ends: true },
            { tag: "after a function in a table", text: "local t = { f = function() return end }\nreturn t", ends: true },
            { tag: "nothing", text: "", ends: false },
            { tag: "in a function", text: "local function f()\n  return 1\nend", ends: false },
            { tag: "in an if", text: "if a then return end", ends: false },
            { tag: "in a loop", text: "while a do return end", ends: false },
            { tag: "in repeat", text: "repeat return until x", ends: false },
            { tag: "in a comment", text: "-- return\n--[[ return ]]", ends: false },
            { tag: "in a string", text: "x = \"return\" .. [[return]]", ends: false },
            { tag: "part of a name", text: "returned = returns", ends: false },
            { tag: "after end in a comment", text: "function f() -- end\n return end", ends: false }
        ];
    }
    function test_endsInReturn(row) {
        compare(Lua.endsInReturn(Lua.scan(row.text).code), row.ends);
    }
}
