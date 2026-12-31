import QtTest
import "../services/SettingsDocs.js" as Docs

// The layout and the sentences Settings.qml writes sleepysettings.toml from. It writes each sentence and heading as a
// comment line, and the section names are what users' files hold.
TestCase {
    name: "SettingsDocs"

    function keysOf(layout) {
        let keys = [];
        for (const card of layout.cards)
            keys = keys.concat(card.keys);
        return keys;
    }
    function allKeys() {
        let keys = [];
        for (const layout of Docs.LAYOUT)
            keys = keys.concat(keysOf(layout));
        return keys;
    }
    function twice(list) {
        return list.filter((x, i) => list.indexOf(x) !== i);
    }
    // one comment line: no line end or other control character, nothing around it
    function oneLine(text) {
        return text !== "" && text === text.trim() && !/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(text);
    }

    // a renamed section would leave the values in users' files behind
    function test_sectionNames() {
        compare(Docs.LAYOUT.map(l => l.tab + "=" + l.section), ["bar=sleepybar", "left=left-island", "centre=centre-island",
            "widgets=right-island", "apps=apps", "notifications=notifications", "theme=theme", "idle=idle", "power=power",
            "display=display", "keybinds=keybinds", "files=config", "window=settings-window"]);
    }

    function test_noKeyTwice() {
        compare(twice(allKeys()), []);
    }

    function test_everyKeyHasASentence() {
        compare(allKeys().filter(k => !Object.prototype.hasOwnProperty.call(Docs.DOCS, k)), []);
    }

    // a sentence for a key no card lists is one for a removed or misspelt key
    function test_everySentenceHasAKey() {
        const keys = allKeys();
        compare(Object.keys(Docs.DOCS).filter(k => !keys.includes(k)), []);
    }

    // Settings.qml puts the range and the default after the sentence
    function test_sentences() {
        compare(Object.keys(Docs.DOCS).filter(k => !oneLine(Docs.DOCS[k]) || !Docs.DOCS[k].endsWith(".")), []);
        compare(Object.keys(Docs.SECTIONS).filter(t => !oneLine(Docs.SECTIONS[t]) || !Docs.SECTIONS[t].endsWith(".")), []);
    }

    function test_sectionSentences() {
        const tabs = Docs.LAYOUT.map(l => l.tab);
        compare(Object.keys(Docs.SECTIONS).filter(t => !tabs.includes(t)), []);
        // keybinds has no sentence of its own today
        compare(tabs.filter(t => t !== "keybinds" && Docs.SECTIONS[t] === undefined), []);
    }

    function test_cards() {
        for (const layout of Docs.LAYOUT) {
            const titles = layout.cards.map(c => c.title);
            compare(twice(titles), [], layout.tab);
            compare(titles.filter(t => !oneLine(t)), [], layout.tab);
            compare(layout.cards.filter(c => c.keys.length === 0).map(c => c.title), [], layout.tab);
        }
    }

    // a misspelt laptop key would be written without its "Only used on a laptop" line
    function test_laptopKeysAreInTheirSection() {
        for (const layout of Docs.LAYOUT) {
            const keys = keysOf(layout);
            compare((layout.laptopKeys ?? []).filter(k => !keys.includes(k)), [], layout.tab);
        }
    }

    function test_whatNeedsAProgramOrALaptop() {
        const by = Object.create(null);
        for (const layout of Docs.LAYOUT)
            by[layout.tab] = layout;
        compare(by.theme.needs, ["matugen"]);
        compare(by.idle.needs, ["hypridle"]);
        compare(by.idle.laptopKeys, ["idleBatSuspend", "idleBatSuspendMin"]);
        compare(by.idle.cards.filter(c => c.laptop).map(c => c.title), ["On battery"]);
        compare(Docs.LAYOUT.filter(l => l.laptop).map(l => l.tab), ["power"]);
    }
}
