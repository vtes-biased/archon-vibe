/// League standings computation shared between frontend (WASM) and backend (PyO3).
/// Modes: RTP (full rating total), Score (preliminary GW/VP/TP only), GP (position-based points).
use crate::model::{arg, league, standing_row, tournament_config};
use json::JsonValue;

use crate::error::EngineError;
use crate::ratings::compute_rating_points;

#[derive(Debug, Clone, Copy)]
struct TournamentResult {
    gw: f64,
    vp: f64,
    tp: i32,
    points: i32,
}

/// A player's aggregated league standing entry.
#[derive(Debug, Clone)]
struct PlayerEntry {
    user_uid: String,
    gw: f64,
    vp: f64,
    tp: i32,
    points: i32, // RTP or GP points
    tournaments_count: i32,
}

fn cmp_mode(mode: &str, a: (i32, f64, f64, i32), b: (i32, f64, f64, i32)) -> std::cmp::Ordering {
    match mode {
        "Score" => {
            b.1.total_cmp(&a.1)
                .then(b.2.total_cmp(&a.2))
                .then(b.3.cmp(&a.3))
        }
        _ => {
            b.0.cmp(&a.0)
                .then(b.1.total_cmp(&a.1))
                .then(b.2.total_cmp(&a.2))
                .then(b.3.cmp(&a.3))
        }
    }
}

/// Computes league standings from `{standings_mode, best_n?, tournaments: [{uid, rank, standings,
/// player_count, finals}]}`. Output: entries sorted by rank, `{user_uid, gw, vp, tp, points, rank, tournaments_count}`.
pub fn compute_league_standings(config_json: &str) -> Result<String, EngineError> {
    let config = json::parse(config_json)?;
    let mode = config[tournament_config::STANDINGS_MODE]
        .as_str()
        .unwrap_or("RTP");
    let best_n: Option<usize> = config[league::BEST_N].as_usize().filter(|&n| n > 0);

    let mut player_results: std::collections::HashMap<String, Vec<TournamentResult>> =
        std::collections::HashMap::new();

    for tournament in config[arg::TOURNAMENTS].members() {
        let rank = tournament[arg::RANK].as_str().unwrap_or("");
        let player_count = tournament[arg::PLAYER_COUNT].as_i32().unwrap_or(0);

        // GP and RTP score by *final* placement (winner 1st even if they did not lead
        // the preliminaries; other finalists tie for 2nd), resolved once per tournament.
        let winner = tournament[arg::WINNER].as_str().unwrap_or("");
        let final_place: std::collections::HashMap<String, (usize, i32)> = if mode == "Score" {
            std::collections::HashMap::new()
        } else {
            crate::tournament::compute_final_standings(&tournament[arg::STANDINGS], winner)
                .iter()
                .filter_map(|s| {
                    Some((
                        s[arg::USER_UID].as_str()?.to_string(),
                        (
                            s[arg::RANK].as_usize()?,
                            s[standing_row::FINALIST_POSITION].as_i32().unwrap_or(0),
                        ),
                    ))
                })
                .collect()
        };

        // Non-Score modes use the SAME per-tournament VP/GW total as the global rating
        // (compute_rating_vp_gw): prelim + finals + the no-final tournament-win GW.
        let has_finals = !tournament[arg::FINALS].is_empty();
        let final_played = crate::tournament::final_played(&tournament[arg::STANDINGS]);
        let finals_by_uid: std::collections::HashMap<String, (f64, f64, i32)> = tournament
            [arg::FINALS]
            .members()
            .filter_map(|s| {
                Some((
                    s[arg::PLAYER_UID].as_str()?.to_string(),
                    (
                        s[arg::GW].as_f64().unwrap_or(0.0),
                        s[arg::VP].as_f64().unwrap_or(0.0),
                        s[arg::TP].as_i32().unwrap_or(0),
                    ),
                ))
            })
            .collect();

        for standing in tournament[arg::STANDINGS].members() {
            let uid = standing[arg::USER_UID].as_str().unwrap_or("").to_string();
            if uid.is_empty() {
                continue;
            }
            // Proxy (non-competing official stood in): not a league participant at all
            // — exclude entirely (not just zero-scored, or they'd inflate tournaments_count).
            if standing[arg::NON_COMPETING].as_bool().unwrap_or(false) {
                continue;
            }
            // DQ'd: earns no league standing either (mirrors ratings.py _is_disqualified).
            // player_count is unaffected — it still counts them, lifting others' coefficient.
            if standing[arg::DISQUALIFIED].as_bool().unwrap_or(false) {
                continue;
            }
            if crate::tournament::is_no_show(standing, winner) {
                continue;
            }
            let gw = standing[arg::GW].as_f64().unwrap_or(0.0);
            let vp = standing[arg::VP].as_f64().unwrap_or(0.0);
            let tp = standing[arg::TP].as_i32().unwrap_or(0);

            let results = player_results.entry(uid.clone()).or_default();

            if mode == "Score" {
                // Prelim-only (compute_preliminary_standings sums rounds only); finals
                // and the win GW are deliberately excluded, with or without a final.
                results.push(TournamentResult {
                    gw,
                    vp,
                    tp,
                    points: 0,
                });
                continue;
            }

            let (fgw, fvp, ftp) = finals_by_uid.get(&uid).copied().unwrap_or((0.0, 0.0, 0));
            let win_gw = if !has_finals && uid == winner && final_played {
                1.0
            } else {
                0.0
            };
            let total_gw = gw + fgw + win_gw;
            let total_vp = vp + fvp;
            let total_tp = tp + ftp;

            let points = match mode {
                "RTP" => {
                    // The full total, to match the global rating.
                    let finalist_position = final_place.get(&uid).map_or(0, |&(_, fp)| fp);
                    compute_rating_points(
                        total_vp,
                        total_gw as i32,
                        finalist_position,
                        player_count,
                        rank,
                    )
                }
                "GP" => {
                    let place = final_place.get(&uid).map_or(0, |&(rank, _)| rank);
                    compute_gp_points(place, 0)
                }
                _ => {
                    return Err(EngineError::internal(format!(
                        "Unknown standings mode: {}",
                        mode
                    )));
                }
            };
            results.push(TournamentResult {
                gw: total_gw,
                vp: total_vp,
                tp: total_tp,
                points,
            });
        }
    }

    let mut sorted: Vec<PlayerEntry> = player_results
        .into_iter()
        .map(|(user_uid, mut results)| {
            let tournaments_count = results.len() as i32;
            if let Some(n) = best_n {
                if results.len() > n {
                    results.sort_by(|a, b| {
                        cmp_mode(
                            mode,
                            (a.points, a.gw, a.vp, a.tp),
                            (b.points, b.gw, b.vp, b.tp),
                        )
                    });
                    results.truncate(n);
                }
            }
            let (mut gw, mut vp, mut tp, mut points) = (0.0, 0.0, 0, 0);
            for r in &results {
                gw += r.gw;
                vp += r.vp;
                tp += r.tp;
                points += r.points;
            }
            PlayerEntry {
                user_uid,
                gw,
                vp,
                tp,
                points,
                tournaments_count,
            }
        })
        .collect();

    sorted.sort_by(|a, b| {
        cmp_mode(
            mode,
            (a.points, a.gw, a.vp, a.tp),
            (b.points, b.gw, b.vp, b.tp),
        )
    });

    // Assign ranks with ties
    let mut result = JsonValue::Array(Vec::new());
    let mut rank = 1;
    let mut passed = 0;
    let mut prev_key: Option<(i32, i64, i64, i32)> = None;

    for entry in &sorted {
        let key = (
            entry.points,
            (entry.gw * 10.0) as i64,
            (entry.vp * 10.0) as i64,
            entry.tp,
        );
        if prev_key.is_some() && Some(key) != prev_key {
            rank += passed;
            passed = 0;
        }
        prev_key = Some(key);
        passed += 1;

        let mut obj = json::object! {
            arg::USER_UID => entry.user_uid.as_str(),
            arg::GW => entry.gw,
            arg::VP => entry.vp,
            arg::TP => entry.tp,
            arg::POINTS => entry.points,
            arg::RANK => rank,
            arg::TOURNAMENTS_COUNT => entry.tournaments_count,
        };
        // For Score mode, points field is not meaningful
        if mode == "Score" {
            obj.remove(arg::POINTS);
        }
        result.push(obj)?;
    }

    Ok(result.dump())
}

/// Compute GP (Grand Prix) points based on final position.
/// Winner=25, Finalists(2-5)=15, 6th=10, 7th=9, 8th=8, 9th=7, 10th=6, 11th+=3
fn compute_gp_points(position: usize, _total: usize) -> i32 {
    match position {
        1 => 25,
        2..=5 => 15,
        6 => 10,
        7 => 9,
        8 => 8,
        9 => 7,
        10 => 6,
        _ => 3,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_rtp_mode() {
        let config = r#"{
            "standings_mode": "RTP",
            "tournaments": [{
                "uid": "t1",
                "rank": "",
                "player_count": 20,
                "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 3.0, "vp": 6.0, "tp": 180, "finalist": true},
                    {"user_uid": "p2", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true},
                    {"user_uid": "p3", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": false}
                ],
                "finals": [
                    {"player_uid": "p1", "gw": 1, "vp": 3.0, "tp": 60},
                    {"player_uid": "p2", "gw": 0, "vp": 1.0, "tp": 24}
                ]
            }]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        assert_eq!(parsed.len(), 3);
        // p1 should be ranked first
        assert_eq!(parsed[0]["user_uid"].as_str().unwrap(), "p1");
        assert_eq!(parsed[0]["rank"].as_i32().unwrap(), 1);
        // p1 gets more RTP as winner
        assert!(parsed[0]["points"].as_i32().unwrap() > parsed[1]["points"].as_i32().unwrap());
        // GW/VP should include finals
        assert_eq!(parsed[0]["gw"].as_f64().unwrap(), 4.0); // 3 prelim + 1 final
        assert_eq!(parsed[0]["vp"].as_f64().unwrap(), 9.0); // 6 prelim + 3 final
                                                            // p3 has no finals data, unchanged
        assert_eq!(parsed[2]["gw"].as_f64().unwrap(), 1.0);
        assert_eq!(parsed[2]["vp"].as_f64().unwrap(), 2.0);
    }

    #[test]
    fn test_rtp_points_count_finals_and_no_final_win_gw() {
        // League RTP points must use the FULL rating total (prelim + finals + the
        // no-final tournament-win GW), matching the global per-tournament rating — not the prelim-only base.
        let pts = |parsed: &json::JsonValue, uid: &str| -> i32 {
            parsed
                .members()
                .find(|e| e["user_uid"].as_str() == Some(uid))
                .unwrap()["points"]
                .as_i32()
                .unwrap()
        };

        // A real final: p1's points include the finals seat (vp 4+2, gw 2+1).
        let with_final = r#"{
            "standings_mode": "RTP",
            "tournaments": [{
                "uid": "t1", "rank": "", "player_count": 20, "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true},
                    {"user_uid": "p2", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": true}
                ],
                "finals": [
                    {"player_uid": "p1", "gw": 1, "vp": 2.0, "tp": 60},
                    {"player_uid": "p2", "gw": 0, "vp": 1.0, "tp": 24}
                ]
            }]
        }"#;
        let a = json::parse(&compute_league_standings(with_final).unwrap()).unwrap();
        assert_eq!(pts(&a, "p1"), compute_rating_points(6.0, 3, 1, 20, ""));
        assert_eq!(pts(&a, "p2"), compute_rating_points(3.0, 1, 2, 20, ""));

        // No final (finals=[]) but a winner is set (a no-final import): the winner —
        // and only the winner — gets the +1 tournament-win GW in the points base.
        let no_final = r#"{
            "standings_mode": "RTP",
            "tournaments": [{
                "uid": "t1", "rank": "", "player_count": 12, "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 1.0, "vp": 3.0, "tp": 90, "finalist": true},
                    {"user_uid": "p2", "gw": 1.0, "vp": 2.0, "tp": 60, "finalist": true}
                ],
                "finals": []
            }]
        }"#;
        let b = json::parse(&compute_league_standings(no_final).unwrap()).unwrap();
        assert_eq!(pts(&b, "p1"), compute_rating_points(3.0, 2, 1, 12, "")); // gw 1 + win 1
        assert_eq!(pts(&b, "p2"), compute_rating_points(2.0, 1, 2, 12, "")); // no win GW
    }

    #[test]
    fn test_score_mode_prelim_only() {
        let config = r#"{
            "standings_mode": "Score",
            "tournaments": [{
                "uid": "t1",
                "rank": "",
                "player_count": 20,
                "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 3.0, "vp": 5.0, "tp": 180, "finalist": true},
                    {"user_uid": "p2", "gw": 3.0, "vp": 4.0, "tp": 156, "finalist": true},
                    {"user_uid": "p3", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": false}
                ],
                "finals": [
                    {"player_uid": "p1", "gw": 1, "vp": 3.0, "tp": 60},
                    {"player_uid": "p2", "gw": 0, "vp": 1.0, "tp": 24}
                ]
            }]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        // Standings are prelim-only; league Score mode uses them directly
        let p1 = &parsed[0];
        assert_eq!(p1["user_uid"].as_str().unwrap(), "p1");
        assert_eq!(p1["gw"].as_f64().unwrap(), 3.0);
        assert_eq!(p1["vp"].as_f64().unwrap(), 5.0);
        assert_eq!(p1["tp"].as_i32().unwrap(), 180);
    }

    #[test]
    fn test_gp_mode() {
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [{
                "uid": "t1",
                "rank": "",
                "player_count": 20,
                "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 3.0, "vp": 6.0, "tp": 180, "finalist": true},
                    {"user_uid": "p2", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true},
                    {"user_uid": "p3", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": false}
                ],
                "finals": []
            }]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        assert_eq!(parsed[0]["points"].as_i32().unwrap(), 25); // winner
        assert_eq!(parsed[1]["points"].as_i32().unwrap(), 15); // finalist
        assert_eq!(parsed[2]["points"].as_i32().unwrap(), 15); // 3rd = still finalist range
    }

    #[test]
    fn test_gp_mode_ties_share_rank_and_skip() {
        // p6 & p7 are tied on (gw, vp, tp): both get 6th-place GP points (10),
        // and rank 7 is skipped so p8 gets 8th-place points (8), not 9.
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [{
                "uid": "t1", "rank": "", "player_count": 8, "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 3.0, "vp": 6.0, "tp": 180, "finalist": true},
                    {"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true},
                    {"user_uid": "p3", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true},
                    {"user_uid": "p4", "gw": 1.0, "vp": 3.0, "tp": 120, "finalist": true},
                    {"user_uid": "p5", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": true},
                    {"user_uid": "p6", "gw": 0.0, "vp": 1.0, "tp": 80, "finalist": false},
                    {"user_uid": "p7", "gw": 0.0, "vp": 1.0, "tp": 80, "finalist": false},
                    {"user_uid": "p8", "gw": 0.0, "vp": 0.0, "tp": 40, "finalist": false}
                ],
                "finals": []
            }]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        let pts = |uid: &str| -> i32 {
            parsed
                .members()
                .find(|e| e["user_uid"].as_str() == Some(uid))
                .unwrap_or_else(|| panic!("{uid} missing"))["points"]
                .as_i32()
                .unwrap()
        };
        assert_eq!(pts("p1"), 25);
        assert_eq!(pts("p6"), 10, "tied 6th gets 6th-place points");
        assert_eq!(pts("p7"), 10, "tied 6th gets 6th-place points");
        assert_eq!(pts("p8"), 8, "rank 7 skipped, p8 is 8th");
    }

    #[test]
    fn test_gp_non_prelim_first_winner() {
        // p2 wins the finals despite finishing 2nd in the prelims: the finals winner
        // scores 25 (GP rank 1), the prelim leader drops to the flat 2nd-5th band (15).
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [{
                "uid": "t1", "rank": "", "player_count": 10, "winner": "p2",
                "standings": [
                    {"user_uid": "p1", "gw": 3.0, "vp": 6.0, "tp": 180, "finalist": true},
                    {"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true},
                    {"user_uid": "p3", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true},
                    {"user_uid": "p4", "gw": 1.0, "vp": 3.0, "tp": 120, "finalist": true},
                    {"user_uid": "p5", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": true},
                    {"user_uid": "p6", "gw": 0.0, "vp": 1.0, "tp": 80, "finalist": false}
                ],
                "finals": [
                    {"player_uid": "p2", "gw": 1, "vp": 3.0, "tp": 60},
                    {"player_uid": "p1", "gw": 0, "vp": 2.0, "tp": 48}
                ]
            }]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        let pts = |uid: &str| -> i32 {
            parsed
                .members()
                .find(|e| e["user_uid"].as_str() == Some(uid))
                .unwrap_or_else(|| panic!("{uid} missing"))["points"]
                .as_i32()
                .unwrap()
        };
        assert_eq!(
            pts("p2"),
            25,
            "finals winner scores 25 even from prelim 2nd"
        );
        assert_eq!(
            pts("p1"),
            15,
            "prelim leader who lost the finals drops to 15"
        );
        assert_eq!(pts("p3"), 15);
        assert_eq!(pts("p4"), 15);
        assert_eq!(pts("p5"), 15);
        assert_eq!(pts("p6"), 10, "top non-finalist is 6th");
    }

    #[test]
    fn test_gp_rank_resets_between_tournaments() {
        // Guards the per-tournament reset of rank state. T1 ends on a tie at rank 2
        // (b,c); T2's first player d shares that exact key and must not inherit it.
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [
                {"uid":"t1","rank":"","player_count":3,"winner":"a","standings":[
                    {"user_uid":"a","gw":2.0,"vp":6.0,"tp":120,"finalist":true},
                    {"user_uid":"b","gw":1.0,"vp":3.0,"tp":60,"finalist":false},
                    {"user_uid":"c","gw":1.0,"vp":3.0,"tp":60,"finalist":false}
                ],"finals":[]},
                {"uid":"t2","rank":"","player_count":2,"winner":"d","standings":[
                    {"user_uid":"d","gw":1.0,"vp":3.0,"tp":60,"finalist":true},
                    {"user_uid":"e","gw":0.0,"vp":1.0,"tp":40,"finalist":false}
                ],"finals":[]}
            ]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        let pts = |uid: &str| -> i32 {
            parsed
                .members()
                .find(|e| e["user_uid"].as_str() == Some(uid))
                .unwrap_or_else(|| panic!("{uid} missing"))["points"]
                .as_i32()
                .unwrap()
        };
        assert_eq!(
            pts("d"),
            25,
            "T2 leader must be rank 1, not carried-over rank 2"
        );
        assert_eq!(pts("a"), 25);
        assert_eq!(pts("b"), 15);
        assert_eq!(pts("c"), 15);
        assert_eq!(pts("e"), 15);
    }

    #[test]
    fn no_show_earns_no_league_standing() {
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [
                {"uid":"t1","rank":"","player_count":3,"winner":"a","standings":[
                    {"user_uid":"a","gw":2.0,"vp":6.0,"tp":120,"finalist":true},
                    {"user_uid":"b","gw":1.0,"vp":3.0,"tp":60,"finalist":false},
                    {"user_uid":"n","gw":0.0,"vp":0.0,"tp":0,"finalist":false}
                ],"finals":[]}
            ]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        assert!(
            parsed
                .members()
                .all(|e| e["user_uid"].as_str() != Some("n")),
            "the no-show earns no league entry"
        );
        assert_eq!(parsed.len(), 2, "only the two who played stand");
    }

    #[test]
    fn test_gp_points() {
        assert_eq!(compute_gp_points(1, 20), 25);
        assert_eq!(compute_gp_points(2, 20), 15);
        assert_eq!(compute_gp_points(5, 20), 15);
        assert_eq!(compute_gp_points(6, 20), 10);
        assert_eq!(compute_gp_points(10, 20), 6);
        assert_eq!(compute_gp_points(11, 20), 3);
        assert_eq!(compute_gp_points(50, 100), 3);
    }

    #[test]
    fn test_multiple_tournaments() {
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [
                {
                    "uid": "t1", "rank": "", "player_count": 10, "winner": "p1",
                    "standings": [
                        {"user_uid": "p1", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": true},
                        {"user_uid": "p2", "gw": 1.0, "vp": 2.0, "tp": 60, "finalist": false}
                    ],
                    "finals": []
                },
                {
                    "uid": "t2", "rank": "", "player_count": 10, "winner": "p2",
                    "standings": [
                        {"user_uid": "p2", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": true},
                        {"user_uid": "p1", "gw": 1.0, "vp": 2.0, "tp": 60, "finalist": false}
                    ],
                    "finals": []
                }
            ]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        // Both have 25+15 = 40 GP points — should be tied at rank 1
        assert_eq!(parsed[0]["points"].as_i32().unwrap(), 40);
        assert_eq!(parsed[1]["points"].as_i32().unwrap(), 40);
        assert_eq!(parsed[0]["rank"].as_i32().unwrap(), 1);
        assert_eq!(parsed[1]["rank"].as_i32().unwrap(), 1);
        // Both played 2 tournaments
        assert_eq!(parsed[0]["tournaments_count"].as_i32().unwrap(), 2);
    }

    #[test]
    fn test_real_data_gp_mode() {
        // 5-player event, all 5 in the final (finalist flags set, as every
        // importer/engine writer does). lionel has 2 prelim GW + the finals GW.
        let config = r#"{
            "standings_mode": "GP",
            "tournaments": [{
                "uid": "t1",
                "rank": "",
                "player_count": 5,
                "winner": "lionel",
                "standings": [
                    {"user_uid": "lionel", "gw": 2.0, "vp": 6.5, "tp": 120, "finalist": true},
                    {"user_uid": "p2", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": true},
                    {"user_uid": "p3", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": true},
                    {"user_uid": "p4", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": true},
                    {"user_uid": "p5", "gw": 0.0, "vp": 0.0, "tp": 42, "finalist": true}
                ],
                "finals": [
                    {"player_uid": "lionel", "gw": 1, "vp": 5.0, "tp": 60},
                    {"player_uid": "p2", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p3", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p4", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p5", "gw": 0, "vp": 0.0, "tp": 30}
                ]
            }]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        let lionel = parsed
            .members()
            .find(|e| e["user_uid"] == "lionel")
            .unwrap();
        // GP: prelim 2GW + finals 1GW = 3GW displayed
        assert_eq!(lionel["gw"].as_f64().unwrap(), 3.0);
        assert_eq!(lionel["vp"].as_f64().unwrap(), 11.5); // 6.5 + 5.0
        assert_eq!(lionel["points"].as_i32().unwrap(), 25); // winner = rank 1
        let pts = |uid: &str| {
            parsed.members().find(|e| e["user_uid"] == uid).unwrap()["points"]
                .as_i32()
                .unwrap()
        };
        assert_eq!(pts("p2"), 15, "other finalists tie for 2nd");
        assert_eq!(pts("p5"), 15);
    }

    #[test]
    fn test_real_data_score_mode() {
        let config = r#"{
            "standings_mode": "Score",
            "tournaments": [{
                "uid": "t1",
                "rank": "",
                "player_count": 5,
                "winner": "lionel",
                "standings": [
                    {"user_uid": "lionel", "gw": 2.0, "vp": 6.5, "tp": 120, "finalist": false},
                    {"user_uid": "p2", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": false},
                    {"user_uid": "p3", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": false},
                    {"user_uid": "p4", "gw": 0.0, "vp": 0.5, "tp": 66, "finalist": false},
                    {"user_uid": "p5", "gw": 0.0, "vp": 0.0, "tp": 42, "finalist": false}
                ],
                "finals": [
                    {"player_uid": "lionel", "gw": 1, "vp": 5.0, "tp": 60},
                    {"player_uid": "p2", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p3", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p4", "gw": 0, "vp": 0.0, "tp": 30},
                    {"player_uid": "p5", "gw": 0, "vp": 0.0, "tp": 30}
                ]
            }]
        }"#;
        let result = compute_league_standings(config).unwrap();
        let parsed = json::parse(&result).unwrap();
        let lionel = parsed
            .members()
            .find(|e| e["user_uid"] == "lionel")
            .unwrap();
        // Score: prelim only = 2GW
        assert_eq!(lionel["gw"].as_f64().unwrap(), 2.0);
        assert_eq!(lionel["vp"].as_f64().unwrap(), 6.5);
    }

    #[test]
    fn test_empty_tournaments() {
        let config = r#"{"standings_mode": "RTP", "tournaments": []}"#;
        let result = compute_league_standings(config).unwrap();
        assert_eq!(result, "[]");
    }

    #[test]
    fn test_disqualified_excluded_from_standings() {
        // A DQ'd player (zeroed row) must not appear in the league table — no RTP
        // participation base, no tournaments_count. Mirrors the non_competing skip.
        let config = r#"{
            "standings_mode": "RTP",
            "tournaments": [{
                "uid": "t1", "rank": "", "player_count": 10, "winner": "p1",
                "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": false},
                    {"user_uid": "p2", "gw": 0.0, "vp": 0.0, "tp": 0, "finalist": false, "disqualified": true}
                ],
                "finals": []
            }]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        assert_eq!(parsed.len(), 1);
        assert_eq!(parsed[0]["user_uid"].as_str().unwrap(), "p1");
        assert!(
            parsed.members().all(|e| e["user_uid"] != "p2"),
            "DQ'd player must not earn a league entry"
        );
    }

    #[test]
    fn test_best_n_score_mode() {
        let config = r#"{
            "standings_mode": "Score",
            "best_n": 2,
            "tournaments": [
                {"uid": "t1", "rank": "", "player_count": 10, "winner": "p1", "standings": [
                    {"user_uid": "p1", "gw": 1.0, "vp": 2.0, "tp": 90, "finalist": false},
                    {"user_uid": "p2", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": true}
                ], "finals": []},
                {"uid": "t2", "rank": "", "player_count": 10, "winner": "p1", "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}
                ], "finals": []},
                {"uid": "t3", "rank": "", "player_count": 10, "winner": "p1", "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 4.0, "tp": 140, "finalist": true}
                ], "finals": []},
                {"uid": "t4", "rank": "", "player_count": 10, "winner": "p1", "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 4.0, "tp": 160, "finalist": true}
                ], "finals": []}
            ]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        let p1 = parsed.members().find(|e| e["user_uid"] == "p1").unwrap();
        // Top 2 by (gw, vp, tp): t2 (2, 5, 150) + t4 (2, 4, 160); t3 loses on TP, t1 on GW.
        assert_eq!(p1["gw"].as_f64().unwrap(), 4.0);
        assert_eq!(p1["vp"].as_f64().unwrap(), 9.0);
        assert_eq!(p1["tp"].as_i32().unwrap(), 310);
        assert_eq!(p1["tournaments_count"].as_i32().unwrap(), 4);
        assert!(p1["points"].is_null());

        let p2 = parsed.members().find(|e| e["user_uid"] == "p2").unwrap();
        assert_eq!(p2["gw"].as_f64().unwrap(), 2.0);
        assert_eq!(p2["vp"].as_f64().unwrap(), 4.0);
        assert_eq!(p2["tp"].as_i32().unwrap(), 120);
        assert_eq!(p2["tournaments_count"].as_i32().unwrap(), 1);
    }

    #[test]
    fn test_best_n_rtp_mode() {
        let config = r#"{
            "standings_mode": "RTP",
            "best_n": 2,
            "tournaments": [
                {"uid": "t1", "rank": "", "player_count": 20, "winner": "p1", "standings": [
                    {"user_uid": "p1", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true},
                    {"user_uid": "p2", "gw": 1.0, "vp": 2.0, "tp": 100, "finalist": false}
                ], "finals": [
                    {"player_uid": "p1", "gw": 1, "vp": 2.0, "tp": 60}
                ]},
                {"uid": "t2", "rank": "", "player_count": 10, "winner": "p2", "standings": [
                    {"user_uid": "p1", "gw": 0.0, "vp": 1.0, "tp": 60, "finalist": false},
                    {"user_uid": "p2", "gw": 2.0, "vp": 4.0, "tp": 120, "finalist": true}
                ], "finals": []},
                {"uid": "t3", "rank": "", "player_count": 20, "winner": "p2", "standings": [
                    {"user_uid": "p1", "gw": 1.0, "vp": 3.0, "tp": 120, "finalist": true},
                    {"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}
                ], "finals": []}
            ]
        }"#;
        let parsed = json::parse(&compute_league_standings(config).unwrap()).unwrap();
        let p1 = parsed.members().find(|e| e["user_uid"] == "p1").unwrap();
        let r1 = compute_rating_points(7.0, 3, 1, 20, "");
        let r3 = compute_rating_points(3.0, 1, 2, 20, "");
        assert_eq!(p1["points"].as_i32().unwrap(), r1 + r3);
        assert_eq!(p1["gw"].as_f64().unwrap(), 4.0);
        assert_eq!(p1["vp"].as_f64().unwrap(), 10.0);
        assert_eq!(p1["tp"].as_i32().unwrap(), 330);
        assert_eq!(p1["tournaments_count"].as_i32().unwrap(), 3);
    }

    #[test]
    fn test_best_n_gp_mode_tiebreak_and_null_zero() {
        let make_config = |best_n_field: &str| {
            format!(
                r#"{{
                    "standings_mode": "GP",
                    {best_n_field}
                    "tournaments": [
                        {{"uid": "t1", "rank": "", "player_count": 10, "winner": "p1", "standings": [
                            {{"user_uid": "p1", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}},
                            {{"user_uid": "p2", "gw": 1.0, "vp": 2.0, "tp": 90, "finalist": true}}
                        ], "finals": []}},
                        {{"uid": "t2", "rank": "", "player_count": 10, "winner": "p2", "standings": [
                            {{"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}},
                            {{"user_uid": "p1", "gw": 1.0, "vp": 3.0, "tp": 108, "finalist": true}}
                        ], "finals": []}},
                        {{"uid": "t3", "rank": "", "player_count": 10, "winner": "p2", "standings": [
                            {{"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}},
                            {{"user_uid": "p1", "gw": 1.0, "vp": 4.0, "tp": 120, "finalist": true}}
                        ], "finals": []}},
                        {{"uid": "t4", "rank": "", "player_count": 10, "winner": "p2", "standings": [
                            {{"user_uid": "p2", "gw": 2.0, "vp": 5.0, "tp": 150, "finalist": true}},
                            {{"user_uid": "p1", "gw": 0.0, "vp": 1.0, "tp": 60, "finalist": true}}
                        ], "finals": []}}
                    ]
                }}"#
            )
        };

        // Best 2 for p1: t1 (25 pts, 3 GW with win, 5 VP, 150 TP) + t3 (15 pts, 1 GW, 4 VP, 120 TP),
        // beating t2 and t4 which also scored 15 GP pts.
        let capped =
            json::parse(&compute_league_standings(&make_config(r#""best_n": 2,"#)).unwrap())
                .unwrap();
        let p1 = capped.members().find(|e| e["user_uid"] == "p1").unwrap();
        assert_eq!(p1["points"].as_i32().unwrap(), 40);
        assert_eq!(p1["gw"].as_f64().unwrap(), 4.0);
        assert_eq!(p1["vp"].as_f64().unwrap(), 9.0);
        assert_eq!(p1["tp"].as_i32().unwrap(), 270);
        assert_eq!(p1["tournaments_count"].as_i32().unwrap(), 4);

        let all_omitted = compute_league_standings(&make_config("")).unwrap();
        let all_null = compute_league_standings(&make_config(r#""best_n": null,"#)).unwrap();
        let all_zero = compute_league_standings(&make_config(r#""best_n": 0,"#)).unwrap();
        assert_eq!(all_omitted, all_null);
        assert_eq!(all_omitted, all_zero);
        let uncapped = json::parse(&all_zero).unwrap();
        let p1_all = uncapped.members().find(|e| e["user_uid"] == "p1").unwrap();
        assert_eq!(p1_all["points"].as_i32().unwrap(), 70);
        assert_eq!(p1_all["tournaments_count"].as_i32().unwrap(), 4);
    }
}
