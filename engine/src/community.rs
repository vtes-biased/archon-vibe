//! The community-link type table and the address rules read off a URL.

use crate::model::arg;

/// `(type, placement, media, ask)`: `ask` marks platforms serving a club and a
/// person alike, where the editor asks instead of assuming `placement`. A type
/// without `media` cannot be content.
pub const LINK_TYPES: &[(&str, &str, &str, bool)] = &[
    ("discord", "channel", "", false),
    ("telegram", "channel", "", false),
    ("whatsapp", "channel", "", false),
    ("forum", "channel", "", false),
    ("facebook", "channel", "social", true),
    ("website", "content", "read", true),
    ("blog", "content", "read", false),
    ("youtube", "content", "watch", false),
    ("twitch", "content", "watch", false),
    ("spotify", "content", "watch", false),
    ("instagram", "channel", "social", true),
    ("x", "channel", "social", true),
    ("bluesky", "channel", "social", true),
    ("reddit", "channel", "social", false),
    ("other", "content", "read", true),
];

pub const PLACEMENTS: &[&str] = &["channel", "content", "profile"];

pub const MEDIA_KINDS: &[&str] = &["watch", "read", "social"];

pub fn community_link_reference_json() -> String {
    let mut types = json::JsonValue::new_array();
    for (link_type, placement, media, ask) in LINK_TYPES {
        let media = if media.is_empty() {
            json::Null
        } else {
            json::JsonValue::from(*media)
        };
        types
            .push(json::object! {
                arg::TYPE => *link_type,
                arg::PLACEMENT => *placement,
                arg::MEDIA => media,
                arg::ASK => *ask,
            })
            .unwrap();
    }
    json::object! {
        arg::TYPES => types,
        arg::PLACEMENTS => PLACEMENTS.to_vec(),
        arg::MEDIA_KINDS => MEDIA_KINDS.to_vec(),
    }
    .dump()
}

struct Address<'a> {
    host: String,
    path: &'a str,
    query: Vec<&'a str>,
}

fn address(url: &str) -> Address<'_> {
    let url = url.trim();
    let rest = match url.find("://") {
        Some(i) => &url[i + 3..],
        None => url,
    };
    let rest = rest.split('#').next().unwrap_or("");
    let (rest, query) = match rest.split_once('?') {
        Some((r, q)) => (r, q),
        None => (rest, ""),
    };
    let (host, path) = match rest.find('/') {
        Some(i) => (&rest[..i], &rest[i..]),
        None => (rest, ""),
    };
    let mut host = host.to_ascii_lowercase();
    for prefix in ["www.", "m."] {
        if let Some(stripped) = host.strip_prefix(prefix) {
            host = stripped.to_string();
        }
    }
    let query = query
        .split('&')
        .filter(|p| !p.is_empty() && !p.starts_with("utm_"))
        .collect();
    Address {
        host,
        path: path.trim_end_matches('/'),
        query,
    }
}

/// The identity two members' links are compared on: scheme, `www.`, a trailing
/// slash, the fragment and tracking parameters do not make a different site.
pub fn link_key(url: &str) -> String {
    let a = address(url);
    let mut key = format!("{}{}", a.host, a.path);
    if !a.query.is_empty() {
        key.push('?');
        key.push_str(&a.query.join("&"));
    }
    key
}

/// The type and placement an address settles on its own, each `None` where the
/// address alone cannot tell.
pub fn detect(url: &str) -> (Option<&'static str>, Option<&'static str>) {
    let a = address(url);
    let path = a.path.to_ascii_lowercase();
    let on = |hosts: &[&str]| hosts.iter().any(|h| a.host == *h);
    if path.ends_with("/memberlist.php") && a.query.contains(&"mode=viewprofile") {
        return (Some("forum"), Some("profile"));
    }
    if on(&["discord.gg", "discord.com", "discordapp.com"]) {
        return (Some("discord"), Some("channel"));
    }
    if on(&["t.me", "telegram.me"]) {
        return (Some("telegram"), Some("channel"));
    }
    if on(&["chat.whatsapp.com", "wa.me", "whatsapp.com"]) {
        return (Some("whatsapp"), Some("channel"));
    }
    if on(&["facebook.com", "fb.com", "fb.me"]) {
        let group = path.starts_with("/groups/");
        return (Some("facebook"), group.then_some("channel"));
    }
    if on(&["youtube.com", "youtu.be"]) {
        return (Some("youtube"), Some("content"));
    }
    if a.host == "twitch.tv" {
        return (Some("twitch"), Some("content"));
    }
    if on(&["open.spotify.com", "spotify.com"]) {
        return (Some("spotify"), Some("content"));
    }
    if a.host == "instagram.com" {
        return (Some("instagram"), None);
    }
    if on(&["x.com", "twitter.com"]) {
        return (Some("x"), None);
    }
    if a.host == "bsky.app" {
        return (Some("bluesky"), None);
    }
    if on(&["reddit.com", "old.reddit.com"]) {
        let person = path.starts_with("/u/") || path.starts_with("/user/");
        return (
            Some("reddit"),
            Some(if person { "profile" } else { "channel" }),
        );
    }
    if a.host == "vtesdecks.com" {
        let person = path.starts_with("/user/");
        return (
            Some("website"),
            Some(if person { "profile" } else { "content" }),
        );
    }
    (None, None)
}

pub fn detect_community_link_json(url: &str) -> String {
    let (link_type, placement) = detect(url);
    json::object! {
        arg::TYPE => link_type,
        arg::PLACEMENT => placement,
        arg::KEY => link_key(url),
    }
    .dump()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_table_consistency() {
        let mut seen = std::collections::HashSet::new();
        for (link_type, placement, media, _) in LINK_TYPES {
            assert!(seen.insert(*link_type), "duplicate link type {link_type}");
            assert!(
                *placement != "content" || MEDIA_KINDS.contains(media),
                "content type {link_type} has no media"
            );
            assert!(
                media.is_empty() || MEDIA_KINDS.contains(media),
                "{link_type} has unknown media {media}"
            );
            assert!(PLACEMENTS.contains(placement), "{link_type} placement");
        }
    }

    #[test]
    fn test_link_key_ignores_presentation() {
        assert_eq!(link_key("https://www.vtes.es/"), "vtes.es");
        assert_eq!(link_key("http://vtes.es#news"), "vtes.es");
        assert_eq!(
            link_key("https://ec27.vtes.de/?utm_source=x"),
            "ec27.vtes.de"
        );
        assert_ne!(
            link_key("https://facebook.com/profile.php?id=1"),
            link_key("https://facebook.com/profile.php?id=2")
        );
        assert_ne!(
            link_key("https://vtesdecks.com/user/a"),
            link_key("https://vtesdecks.com/user/b")
        );
    }

    #[test]
    fn test_detect_settles_only_unambiguous_addresses() {
        assert_eq!(
            detect("https://discord.gg/abc"),
            (Some("discord"), Some("channel"))
        );
        assert_eq!(
            detect("https://www.youtube.com/@lyons"),
            (Some("youtube"), Some("content"))
        );
        assert_eq!(
            detect("https://facebook.com/groups/vtes"),
            (Some("facebook"), Some("channel"))
        );
        assert_eq!(
            detect("https://facebook.com/vtesgreece"),
            (Some("facebook"), None)
        );
        assert_eq!(
            detect("https://instagram.com/khanjugar"),
            (Some("instagram"), None)
        );
        assert_eq!(
            detect("https://vtesdecks.com/user/jaovexe"),
            (Some("website"), Some("profile"))
        );
        assert_eq!(
            detect("https://reddit.com/r/VTES/"),
            (Some("reddit"), Some("channel"))
        );
        assert_eq!(
            detect("https://forum.vekn.de/memberlist.php?mode=viewprofile&u=2"),
            (Some("forum"), Some("profile"))
        );
        assert_eq!(detect("https://codex-of-the-damned.org"), (None, None));
    }
}
