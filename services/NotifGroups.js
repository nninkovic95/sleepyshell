.pragma library

// Which Notifications are repeats of each other, for Notifs. No state: Notifs works the groups out of its
// list, which is capped, so nothing here grows.

// The same: from the same program, saying the same. The program is its desktop entry AND its app name: a
// sender that fakes only one of them does not join another program's group. Urgent and normal ones stay apart,
// and so do those that show different pictures (two screenshots, or two images sent as data, with one text).
function key(desktopEntry, appName, summary, body, image, urgent) {
    return JSON.stringify([desktopEntry, appName, summary, body, image, urgent].map(v => String(v ?? "")));
}

// ---- mute ----
// `mutes` is { program: { name, until } }, replaced whole on every change. Times are in milliseconds.

// a name as it shows: spaces, controls and invisible characters around it are none of it
function shown(s) {
    const blank = "[\\s\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2069\\ufeff]+";
    return String(s ?? "").slice(0, 200).replace(new RegExp(blank, "g"), " ").trim();
}

// The program a mute holds for, or "" when the sender does not name itself: notify-send alone is every
// script's name. Both names, as in key(), so faking one of them does not get another program muted.
function program(desktopEntry, appName) {
    const entry = String(desktopEntry ?? "");
    const name = String(appName ?? "");
    const said = shown(name).toLowerCase();
    if (shown(entry) === "" && (said === "" || said === "notify-send"))
        return "";
    return JSON.stringify([entry, name]);
}

function muted(mutes, program, now) {
    return program !== "" && Object.prototype.hasOwnProperty.call(mutes, program) && now < mutes[program].until;
}

function withMute(mutes, program, name, until) {
    return Object.assign({}, mutes, { [program]: { name: name, until: until } });
}

function without(mutes, program) {
    const out = Object.assign({}, mutes);
    delete out[program];
    return out;
}

// the mutes still running: the same object when none has ended
function running(mutes, now) {
    return Object.keys(mutes).reduce((out, p) => now < mutes[p].until ? out : without(out, p), mutes);
}

// the timed mutes as the text of a file, and back; one without an end is not saved. The file can be damaged or
// edited: only a whole entry counts, only until its end, and never for longer than `longest`
function save(mutes) {
    return JSON.stringify(Object.keys(mutes).reduce((out, p) => isFinite(mutes[p].until) ? Object.assign(out, { [p]: mutes[p] }) : out, {}));
}

function restore(text, now, longest) {
    let saved;
    try {
        saved = JSON.parse(text);
    } catch (e) {
        return {};
    }
    const out = {};
    if (saved === null || typeof saved !== "object" || Array.isArray(saved))
        return out;
    for (const p of Object.keys(saved).slice(0, 100)) {
        const m = saved[p];
        if (p !== "__proto__" && m !== null && typeof m === "object" && typeof m.name === "string"
                && typeof m.until === "number" && m.until > now)
            out[p] = { name: shown(m.name).slice(0, 40), until: Math.min(m.until, now + longest) };
    }
    return out;
}
