import QtTest
import "../services/KeyNames.js" as KeyNames

// Hyprland's key names as words. The codes are xkb keycodes (evdev + 8), as a bind on code: has them.
TestCase {
    name: "KeyNames"

    function test_key_data() {
        return [
            { tag: "mouse button", key: "mouse:272", word: "Left click" },
            { tag: "wheel", key: "mouse_down", word: "Scroll down" },
            { tag: "media key in any case", key: "XF86AudioMute", word: "Mute" },
            { tag: "named key with spaces around", key: " Return ", word: "Enter" },
            { tag: "modifier's other name", key: "MOD4", word: "Super" },
            { tag: "AltGr", key: "ISO_Level3_Shift", word: "AltGr" },
            { tag: "letter", key: "a", word: "A" },
            { tag: "number pad digit", key: "KP_7", word: "Num 7" },
            { tag: "function key", key: "f12", word: "F12" },
            { tag: "unknown XF86 key", key: "XF86KbdBrightnessUp", word: "Kbd Brightness Up" },
            { tag: "unknown name as written", key: "Hyper_L", word: "Hyper_L" },
            { tag: "code: 1", key: "code:10", word: "1" },
            { tag: "code: 0", key: "code:19", word: "0" },
            { tag: "code: top letter row", key: "code:24", word: "Q" },
            { tag: "code: top row end", key: "code:33", word: "P" },
            { tag: "code: home row", key: "code:38", word: "A" },
            { tag: "code: bottom row", key: "code:58", word: "M" },
            { tag: "code: Enter", key: "code:36", word: "Enter" },
            { tag: "code: F1", key: "code:67", word: "F1" },
            { tag: "code: F10", key: "code:76", word: "F10" },
            { tag: "code: F11", key: "code:95", word: "F11" },
            { tag: "code: pad 7", key: "code:79", word: "Num 7" },
            { tag: "code: pad 0", key: "code:90", word: "Num 0" },
            { tag: "code: pad point", key: "code:91", word: "Num ." },
            { tag: "code: pad minus", key: "code:82", word: "Num -" },
            { tag: "code: unknown", key: "code:200", word: "Key 192" }
        ];
    }
    function test_key(row) {
        compare(KeyNames.key(row.key), row.word);
    }

    function test_combo_data() {
        return [
            { tag: "as a config writes it", text: "SUPER + SHIFT + mouse:272", words: "Super + Shift + Left click" },
            { tag: "modifiers in display order", text: "shift+altgr+alt+ctrl+super+a", words: "Super + Ctrl + Alt + AltGr + Shift + A" },
            { tag: "a modifier bound on its own", text: "SUPER + SUPER_L", words: "Super" },
            { tag: "a modifier as the key", text: "CTRL + ALT", words: "Ctrl + Alt" },
            { tag: "the key stays last", text: "SHIFT + SUPER", words: "Shift + Super" },
            { tag: "one modifier", text: "SUPER", words: "Super" },
            { tag: "stray plus signs", text: " + SUPER ++ Q + ", words: "Super + Q" },
            { tag: "nothing", text: "", words: "" }
        ];
    }
    function test_combo(row) {
        compare(KeyNames.combo(row.text), row.words);
    }

    function test_fromCode_data() {
        return [
            { tag: "Enter", code: 36, name: "return" },
            { tag: "Escape", code: 9, name: "escape" },
            { tag: "space", code: 65, name: "space" },
            { tag: "digit", code: 10, name: "1" },
            { tag: "zero", code: 19, name: "0" },
            { tag: "F1", code: 67, name: "F1" },
            { tag: "F11", code: 95, name: "F11" },
            { tag: "Page Up", code: 112, name: "prior" },
            { tag: "mute", code: 121, name: "xf86audiomute" },
            { tag: "a letter differs between keyboards", code: 24, name: "" },
            { tag: "so does a sign", code: 20, name: "" },
            { tag: "unknown", code: 208, name: "" }
        ];
    }
    function test_fromCode(row) {
        compare(KeyNames.fromCode(row.code), row.name);
    }

    function test_mod() {
        compare(KeyNames.mod(" Control_R "), "Ctrl");
        compare(KeyNames.mod("mod1"), "Alt");
        compare(KeyNames.mod("q"), undefined);
    }

    function test_mods() {
        compare(KeyNames.mods(0), []);
        compare(KeyNames.mods(65), ["Super", "Shift"]);
        compare(KeyNames.mods(205), ["Super", "Ctrl", "Alt", "AltGr", "Shift"]);
        // Caps Lock and Num Lock are no modifiers of a bind
        compare(KeyNames.mods(2 + 16 + 4), ["Ctrl"]);
    }
}
