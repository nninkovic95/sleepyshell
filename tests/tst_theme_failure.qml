import QtTest
import "../services/ThemeFailure.js" as ThemeFailure

// The words for scripts/theme.py's exit codes (EXIT_* there). EXIT_LOCKED (12) has none: ThemeRun tells nobody.
TestCase {
    name: "ThemeFailure"

    function test_sentence_data() {
        return [
            { tag: "EXIT_NO_PICTURES", code: 3, says: "no pictures in your wallpaper folder" },
            { tag: "EXIT_NO_WALLPAPER", code: 4, says: "no wallpaper on screen" },
            { tag: "EXIT_UNREADABLE", code: 5, says: "gone or can't be read" },
            { tag: "EXIT_ANIMATED", code: 6, says: "animated WebP" },
            { tag: "EXIT_MATUGEN", code: 7, says: "matugen ended with an error" },
            { tag: "EXIT_BROKEN", code: 9, says: "your settings file has a mistake" },
            { tag: "EXIT_TEMPLATES", code: 10, says: "a file they go through can't be used" },
            { tag: "EXIT_NOT_SHOWN", code: 11, says: "but the wallpaper wasn't" },
            { tag: "EXIT_NO_MAGICK", code: 13, says: "ImageMagick is not installed" },
            { tag: "EXIT_NO_ANSWER", code: 124, says: "didn't answer in time" }
        ];
    }
    function test_sentence(row) {
        const text = ThemeFailure.text(row.code);
        verify(text.includes(row.says), text);
        verify(text.endsWith("."), text);
    }

    function test_otherCodesNameTheCode_data() {
        return [{ tag: "1", code: 1 }, { tag: "2", code: 2 }, { tag: "8", code: 8 }, { tag: "127", code: 127 }];
    }
    function test_otherCodesNameTheCode(row) {
        compare(ThemeFailure.text(row.code), "Changing the wallpaper or theme ended with an error (exit " + row.tag + ").");
    }
}
