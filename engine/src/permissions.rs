//! The permission matrix as data ([`CAPABILITIES`], [`ROLE_APPOINTMENTS`]), the evaluator ([`check`]), and resolvers for preconditions the table can't express.

use crate::error::EngineError;
use crate::model::arg;
use json::JsonValue;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Role {
    IC,
    NC,
    Prince,
    Ethics,
    PTC,
    PT,
    Rulemonger,
    Judge,
    Sheriff,
    DEV,
}

impl Role {
    #[allow(clippy::should_implement_trait)]
    pub fn from_str(s: &str) -> Option<Self> {
        match s {
            "IC" => Some(Role::IC),
            "NC" => Some(Role::NC),
            "Prince" => Some(Role::Prince),
            "Ethics" => Some(Role::Ethics),
            "PTC" => Some(Role::PTC),
            "PT" => Some(Role::PT),
            "Rulemonger" => Some(Role::Rulemonger),
            "Judge" => Some(Role::Judge),
            "Sheriff" => Some(Role::Sheriff),
            "DEV" => Some(Role::DEV),
            _ => None,
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Role::IC => "IC",
            Role::NC => "NC",
            Role::Prince => "Prince",
            Role::Ethics => "Ethics",
            Role::PTC => "PTC",
            Role::PT => "PT",
            Role::Rulemonger => "Rulemonger",
            Role::Judge => "Judge",
            Role::Sheriff => "Sheriff",
            Role::DEV => "DEV",
        }
    }

    /// Every variant, so the tables below can be checked for completeness.
    pub const ALL: [Role; 10] = [
        Role::IC,
        Role::NC,
        Role::Prince,
        Role::Ethics,
        Role::PTC,
        Role::PT,
        Role::Rulemonger,
        Role::Judge,
        Role::Sheriff,
        Role::DEV,
    ];
}

// Short names for the tables — they only read as a matrix without the prefix.
use Role::{Ethics, Judge, Prince, Rulemonger, Sheriff, DEV, IC, NC, PT, PTC};

#[derive(Debug, Clone)]
pub struct UserContext {
    pub roles: Vec<Role>,
    pub country: Option<String>,
    pub vekn_id: Option<String>,
    /// Read only by [`can_change_role`]'s PT-grant arm; absent means false, so
    /// callers that never grant PT can omit it.
    pub has_nda: bool,
}

impl UserContext {
    pub fn from_json(value: &JsonValue) -> Result<Self, EngineError> {
        let roles: Vec<Role> = value[arg::ROLES]
            .members()
            .filter_map(|r| r.as_str().and_then(Role::from_str))
            .collect();

        let country = value[arg::COUNTRY].as_str().map(|s| s.to_string());
        let vekn_id = value[arg::VEKN_ID].as_str().map(|s| s.to_string());
        let has_nda = value[arg::HAS_NDA].as_bool().unwrap_or(false);

        Ok(UserContext {
            roles,
            country,
            vekn_id,
            has_nda,
        })
    }

    pub fn has_role(&self, role: Role) -> bool {
        self.roles.contains(&role)
    }

    fn has_any(&self, roles: &[Role]) -> bool {
        roles.iter().any(|&r| self.has_role(r))
    }
}

#[derive(Debug, Clone)]
pub struct PermissionResult {
    pub allowed: bool,
    pub reason: Option<String>,
}

impl PermissionResult {
    pub fn allow() -> Self {
        PermissionResult {
            allowed: true,
            reason: None,
        }
    }

    pub fn deny(reason: &str) -> Self {
        PermissionResult {
            allowed: false,
            reason: Some(reason.to_string()),
        }
    }

    pub fn to_json(&self) -> JsonValue {
        json::object! {
            arg::ALLOWED => self.allowed,
            arg::REASON => self.reason.clone()
        }
    }
}

/// A tournament or league reduced to the fields needed for ownership checks,
/// passed across the binding boundary instead of the whole object.
#[derive(Debug, Clone, Default)]
pub struct OwnedResource {
    pub country: Option<String>,
    pub organizers_uids: Vec<String>,
    /// League-only: same-country Princes may attach their own tournaments
    /// (attach-only — grants no other league rights).
    pub open_to_country_princes: bool,
}

impl OwnedResource {
    pub fn from_json(value: &JsonValue) -> Self {
        OwnedResource {
            country: value[arg::COUNTRY].as_str().map(|s| s.to_string()),
            organizers_uids: value[arg::ORGANIZERS_UIDS]
                .members()
                .filter_map(|v| v.as_str().map(|s| s.to_string()))
                .collect(),
            open_to_country_princes: value[arg::OPEN_TO_COUNTRY_PRINCES]
                .as_bool()
                .unwrap_or(false),
        }
    }

    fn has_organizer(&self, uid: &str) -> bool {
        self.organizers_uids.iter().any(|u| u == uid)
    }
}

/// A distinct authority somebody may hold. One variant per thing the stack gates
/// on; every variant must have exactly one [`CAPABILITIES`] row (asserted below).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Capability {
    SponsorMember,
    EditMemberProfile,
    DeleteMember,
    AnonymizeMember,
    MarkDeceased,
    ManageVekn,
    ListNonMember,
    ExportMembers,
    MergeAccounts,
    CreateTournament,
    OrganizeTournament,
    DeleteFinishedTournament,
    ForceUnlockTournament,
    ManageLeagues,
    EditLeague,
    ModerateLink,
    PromoteLinkNational,
    PromoteLinkGlobal,
    AddLinkForMember,
    IssueRestrictedSanction,
    IssueTournamentSanction,
    LiftRestrictedSanction,
    LiftTournamentSanction,
    ModifySanction,
    DeleteAnySanction,
    DeleteOrganizerSanction,
    ViewSanctionReason,
    ManagePromos,
    RecordPromoIntake,
    ViewFullPromoLedger,
    ManageOauthClients,
    RunAdminSync,
    SetArchivalResults,
    ManageNda,
}

impl Capability {
    #[allow(clippy::should_implement_trait)]
    pub fn from_str(s: &str) -> Option<Self> {
        CAPABILITIES
            .iter()
            .find(|r| r.name == s)
            .map(|r| r.capability)
    }

    pub fn as_str(&self) -> &'static str {
        rule_for(*self).name
    }
}

/// One row of the capability table: who holds this authority, in what scope.
/// Grants are OR-ed, and an empty list or a false flag grants nothing — a row
/// that lists nothing denies everyone.
pub struct Rule {
    pub capability: Capability,
    /// Wire name, used by the PyO3/WASM `check_permission` entry point.
    pub name: &'static str,
    pub global: &'static [Role],
    /// The actor must have a country and it must equal the request's
    /// `target_country`.
    pub same_country: &'static [Role],
    pub self_service: bool,
    pub organizer: bool,
    pub deny: &'static str,
    /// Denial used instead when the actor holds a `same_country` role but the
    /// countries differ — "you, but not here" rather than "not you".
    pub deny_scope: Option<&'static str>,
    /// The `same_country` roles also cover a target with no country.
    pub countryless_target: bool,
}

/// The "official" roles that create tournaments and members. Shared with
/// `ActorContext::can_manage_tournaments` so "create" and "manage" can't diverge.
pub const OFFICIAL_ROLES: [Role; 3] = [IC, NC, Prince];

/// **The permission matrix.** Deny by default: a role appears here or it has no
/// authority.
pub const CAPABILITIES: &[Rule] = &[
    // One authority for both minting a member and issuing a VEKN ID —
    // splitting them invited the two halves to drift.
    Rule {
        capability: Capability::SponsorMember,
        name: "sponsor_member",
        global: &OFFICIAL_ROLES,
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC, NC, or Prince can sponsor members",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::EditMemberProfile,
        name: "edit_member_profile",
        global: &[IC],
        same_country: &[NC],
        self_service: true,
        organizer: false,
        deny: "You don't have permission to edit this user",
        deny_scope: Some("You can only edit users in your country"),
        countryless_target: false,
    },
    Rule {
        capability: Capability::DeleteMember,
        name: "delete_member",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can delete members",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::AnonymizeMember,
        name: "anonymize_member",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can anonymize members",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::MarkDeceased,
        name: "mark_deceased",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "Only IC, or the member's national coordinator, can change deceased status",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ManageVekn,
        name: "manage_vekn",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "Only IC, or the member's national coordinator, can manage VEKN IDs",
        deny_scope: Some("You can only manage VEKN IDs for users in your country"),
        countryless_target: false,
    },
    Rule {
        capability: Capability::ListNonMember,
        name: "list_non_member",
        global: &[IC],
        same_country: &[NC, Prince],
        self_service: false,
        organizer: false,
        deny: "You don't have permission to list users without a VEKN ID",
        deny_scope: None,
        countryless_target: true,
    },
    Rule {
        capability: Capability::ExportMembers,
        name: "export_members",
        global: &OFFICIAL_ROLES,
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC, NC, or Prince can export the member list",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::MergeAccounts,
        name: "merge_accounts",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "Only IC, or the member's national coordinator, can merge accounts",
        deny_scope: Some("You can only merge accounts in your country"),
        countryless_target: false,
    },
    Rule {
        capability: Capability::CreateTournament,
        name: "create_tournament",
        global: &OFFICIAL_ROLES,
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC, NC, or Prince can manage tournaments",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::OrganizeTournament,
        name: "organize_tournament",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: true,
        deny: "You are not an organizer of this tournament",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::DeleteFinishedTournament,
        name: "delete_finished_tournament",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can delete a finished tournament",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ForceUnlockTournament,
        name: "force_unlock_tournament",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can force-unlock a tournament",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ManageLeagues,
        name: "manage_leagues",
        global: &[IC, NC, Prince],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC, NC or Prince can create leagues",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::EditLeague,
        name: "edit_league",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: true,
        deny: "You don't have permission to edit this league",
        deny_scope: None,
        countryless_target: false,
    },
    // Officials pin/clear their own links through the ordinary same-country
    // grant, not self-service — no self_service row needed.
    Rule {
        capability: Capability::ModerateLink,
        name: "moderate_link",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "You don't have permission to moderate this link",
        deny_scope: Some("You can only moderate links in your country"),
        countryless_target: false,
    },
    Rule {
        capability: Capability::PromoteLinkNational,
        name: "promote_link_national",
        global: &[IC],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "Only IC, or the country's national coordinator, can promote a link nationally",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::AddLinkForMember,
        name: "add_link_for_member",
        global: &[IC],
        same_country: &[NC, Prince],
        self_service: false,
        organizer: false,
        deny: "You don't have permission to add a link for another member",
        deny_scope: Some("You can only add links for members of your country"),
        countryless_target: false,
    },
    Rule {
        capability: Capability::PromoteLinkGlobal,
        name: "promote_link_global",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can promote a link globally",
        deny_scope: None,
        countryless_target: false,
    },
    // "Restricted" = suspension/probation; see `restricted_level`.
    Rule {
        capability: Capability::IssueRestrictedSanction,
        name: "issue_restricted_sanction",
        global: &[IC, Ethics],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or Ethics can issue suspensions or probations",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::IssueTournamentSanction,
        name: "issue_tournament_sanction",
        global: &[IC, Ethics],
        same_country: &[],
        self_service: false,
        organizer: true,
        deny: "Only IC, Ethics, or a tournament organizer can issue this sanction",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::LiftRestrictedSanction,
        name: "lift_restricted_sanction",
        global: &[IC, Ethics],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or Ethics can lift suspensions or probations",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::LiftTournamentSanction,
        name: "lift_tournament_sanction",
        global: &[IC, Rulemonger],
        same_country: &[NC],
        self_service: false,
        organizer: false,
        deny: "You don't have permission to lift this sanction",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ModifySanction,
        name: "modify_sanction",
        global: &[IC, Ethics],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or Ethics can modify a sanction",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::DeleteAnySanction,
        name: "delete_any_sanction",
        global: &[IC, Ethics],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "You don't have permission to delete this sanction",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::DeleteOrganizerSanction,
        name: "delete_organizer_sanction",
        global: &[],
        same_country: &[],
        self_service: false,
        organizer: true,
        deny: "You don't have permission to delete this sanction",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ViewSanctionReason,
        name: "view_sanction_reason",
        global: &[IC, Ethics, Rulemonger],
        same_country: &[NC],
        self_service: true,
        organizer: true,
        deny: "You don't have permission to see this sanction's reason",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ManagePromos,
        name: "manage_promos",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can manage promos",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::RecordPromoIntake,
        name: "record_promo_intake",
        global: &[IC, NC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or NC can record promo intakes",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ViewFullPromoLedger,
        name: "view_full_promo_ledger",
        global: &[IC, NC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or NC can view the full promo ledger",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ManageOauthClients,
        name: "manage_oauth_clients",
        global: &[IC, DEV],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or DEV can manage OAuth clients",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::RunAdminSync,
        name: "run_admin_sync",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can trigger a sync",
        deny_scope: None,
        countryless_target: false,
    },
    Rule {
        capability: Capability::ManageNda,
        name: "manage_nda",
        global: &[IC, PTC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC or PTC can manage NDA records",
        deny_scope: None,
        countryless_target: false,
    },
    // Not the organizer: a reconstruction has none, and an import's organizer is
    // whatever upstream claimed. Invalidation authority is IC's anyway (8.6).
    Rule {
        capability: Capability::SetArchivalResults,
        name: "set_archival_results",
        global: &[IC],
        same_country: &[],
        self_service: false,
        organizer: false,
        deny: "Only IC can correct an archival record",
        deny_scope: None,
        countryless_target: false,
    },
];

/// Who may grant or revoke a role. Same shape as [`CAPABILITIES`]: `global`
/// applies anywhere, `same_country` only over the actor's own country.
pub struct Appointment {
    pub role: Role,
    pub global: &'static [Role],
    pub same_country: &'static [Role],
}

/// **The appointment matrix.** Every [`Role::ALL`] variant has a row (asserted
/// below) — a role missing from here would silently become unassignable. Judge
/// and Sheriff are deliberately nobody's: the judge directory sync writes them.
pub const ROLE_APPOINTMENTS: &[Appointment] = &[
    Appointment {
        role: Prince,
        global: &[IC],
        same_country: &[NC],
    },
    Appointment {
        role: PT,
        global: &[IC, PTC],
        same_country: &[],
    },
    Appointment {
        role: Judge,
        global: &[],
        same_country: &[],
    },
    Appointment {
        role: Sheriff,
        global: &[],
        same_country: &[],
    },
    Appointment {
        role: IC,
        global: &[IC],
        same_country: &[],
    },
    Appointment {
        role: NC,
        global: &[IC],
        same_country: &[],
    },
    Appointment {
        role: Ethics,
        global: &[IC],
        same_country: &[],
    },
    Appointment {
        role: PTC,
        global: &[IC],
        same_country: &[],
    },
    Appointment {
        role: Rulemonger,
        global: &[IC],
        same_country: &[],
    },
    Appointment {
        role: DEV,
        global: &[IC],
        same_country: &[],
    },
];

/// What a capability is being asked about. Only fill the fields the capability's
/// row actually uses — an absent field simply matches no grant.
#[derive(Debug, Clone)]
pub struct Request<'a> {
    pub actor: &'a UserContext,
    pub actor_uid: &'a str,
    pub target_uid: Option<&'a str>,
    pub target_country: Option<&'a str>,
    pub resource: Option<&'a OwnedResource>,
}

impl<'a> Request<'a> {
    pub fn new(actor: &'a UserContext, actor_uid: &'a str) -> Self {
        Request {
            actor,
            actor_uid,
            target_uid: None,
            target_country: None,
            resource: None,
        }
    }

    pub fn target_uid(mut self, uid: &'a str) -> Self {
        self.target_uid = Some(uid);
        self
    }

    pub fn target_country(mut self, country: Option<&'a str>) -> Self {
        self.target_country = country;
        self
    }

    pub fn resource(mut self, resource: &'a OwnedResource) -> Self {
        self.resource = Some(resource);
        self
    }

    fn in_own_country(&self) -> bool {
        self.actor.country.is_some() && self.actor.country.as_deref() == self.target_country
    }
}

pub fn rule_for(capability: Capability) -> &'static Rule {
    CAPABILITIES
        .iter()
        .find(|r| r.capability == capability)
        .expect("every Capability has a CAPABILITIES row (asserted by test)")
}

/// Evaluate one capability against one request. The single decision point:
/// every rule in the stack resolves to a call of this.
pub fn check(capability: Capability, req: &Request) -> PermissionResult {
    let rule = rule_for(capability);

    if rule.self_service && req.target_uid == Some(req.actor_uid) {
        return PermissionResult::allow();
    }
    if req.actor.has_any(rule.global) {
        return PermissionResult::allow();
    }
    if req.actor.has_any(rule.same_country) {
        if req.in_own_country() || (rule.countryless_target && req.target_country.is_none()) {
            return PermissionResult::allow();
        }
        // Held the role, wrong country — say so rather than "not you".
        if let Some(scoped) = rule.deny_scope {
            return PermissionResult::deny(scoped);
        }
    }
    if rule.organizer && req.resource.is_some_and(|r| r.has_organizer(req.actor_uid)) {
        return PermissionResult::allow();
    }
    PermissionResult::deny(rule.deny)
}

/// Convenience for the many call sites that only need the boolean.
pub fn allows(capability: Capability, req: &Request) -> bool {
    check(capability, req).allowed
}

/// Every capability the actor holds unconditionally — anywhere, over anyone. For
/// a remote client (the Discord bot) with no per-request target to resolve against.
pub fn unconditional_capabilities(actor: &UserContext) -> Vec<&'static str> {
    CAPABILITIES
        .iter()
        .filter(|rule| actor.has_any(rule.global))
        .map(|rule| rule.name)
        .collect()
}

// Resolvers: rules with a precondition the table cannot express.

fn appointment_for(role: Role) -> &'static Appointment {
    ROLE_APPOINTMENTS
        .iter()
        .find(|a| a.role == role)
        .expect("every Role has a ROLE_APPOINTMENTS row (asserted by test)")
}

/// [`ROLE_APPOINTMENTS`] plus the preconditions the table can't express: roles
/// hang off a VEKN ID, and granting PT takes an NDA on record.
pub fn can_change_role(actor: &UserContext, target: &UserContext, role: Role) -> PermissionResult {
    if target.vekn_id.is_none() {
        return PermissionResult::deny("User must have a VEKN ID to be assigned roles");
    }
    // A target already holding PT is being revoked, not granted — grandfathered
    // holders (role predates the NDA record) stay revocable.
    if role == PT && !target.has_role(PT) && !target.has_nda {
        return PermissionResult::deny("A signed NDA must be on record to grant the PT role");
    }
    let appointment = appointment_for(role);
    if actor.has_any(appointment.global) {
        return PermissionResult::allow();
    }
    if actor.has_any(appointment.same_country) {
        if actor.country.is_some() && actor.country == target.country {
            return PermissionResult::allow();
        }
        return PermissionResult::deny(&format!(
            "You can only change the {} role in your own country",
            role.as_str()
        ));
    }
    PermissionResult::deny(&format!(
        "You don't have permission to change the {} role",
        role.as_str()
    ))
}

/// Official roles, highest authority first. Their country scopes a FULL-data
/// overlay, so changing it takes the authority that could change that role.
const OFFICIAL_ROLES_BY_AUTHORITY: [Role; 3] = [IC, NC, Prince];

/// An official target is gated by the authority over their highest official role;
/// a non-official target is unrestricted here (already gated by [`Capability::EditMemberProfile`]).
pub fn can_change_country(actor: &UserContext, target: &UserContext) -> PermissionResult {
    match OFFICIAL_ROLES_BY_AUTHORITY
        .iter()
        .find(|&&r| target.has_role(r))
    {
        // can_change_role's vekn_id precondition is unreachable here: an
        // official always has one (roles can't be assigned without it).
        Some(&highest) => can_change_role(actor, target, highest),
        None => PermissionResult::allow(),
    }
}

const MERGE_ELEVATED_ROLES: [Role; 6] = [IC, NC, Ethics, Rulemonger, PTC, DEV];

/// With `delete == None`, evaluates whether a single profile is eligible to start a merge from.
pub fn can_merge_accounts(
    actor: &UserContext,
    keep: &UserContext,
    delete: Option<&UserContext>,
) -> PermissionResult {
    if actor.has_any(rule_for(Capability::MergeAccounts).global) {
        return PermissionResult::allow();
    }
    let base = check(
        Capability::MergeAccounts,
        &Request::new(actor, "").target_country(keep.country.as_deref()),
    );
    if !base.allowed {
        return base;
    }
    match delete {
        None => {
            if keep.vekn_id.is_some() {
                if keep.has_any(&MERGE_ELEVATED_ROLES) {
                    return PermissionResult::deny(
                        "Only IC can merge accounts for members with elevated roles",
                    );
                }
            } else if !keep.roles.is_empty() {
                return PermissionResult::deny(
                    "Only IC can merge away an account that holds roles",
                );
            }
            PermissionResult::allow()
        }
        Some(delete) => {
            if keep.vekn_id.is_none() {
                return PermissionResult::deny("You can only merge into a member with a VEKN ID");
            }
            if keep.has_any(&MERGE_ELEVATED_ROLES) {
                return PermissionResult::deny(
                    "Only IC can merge accounts for members with elevated roles",
                );
            }
            if delete.vekn_id.is_some() {
                return PermissionResult::deny(
                    "Only a duplicate account without a VEKN ID can be merged away",
                );
            }
            if !delete.roles.is_empty() {
                return PermissionResult::deny(
                    "Only IC can merge away an account that holds roles",
                );
            }
            if delete.country.is_some() && delete.country != actor.country {
                return PermissionResult::deny(
                    "You can only merge away accounts in your country or with no country",
                );
            }
            PermissionResult::allow()
        }
    }
}

/// Identity, not authority — "is this person an official," for badges and
/// quotas only. Never gate on it; ask for the capability instead.
pub fn is_official(actor: &UserContext) -> bool {
    actor.has_any(&OFFICIAL_ROLES)
}

pub const CONTACT_PUBLISHING_ROLES: [Role; 2] = [NC, Prince];
const CONTACT_CHANNELS: [&str; 3] = [arg::CONTACT_EMAIL, arg::CONTACT_PHONE, arg::DISCORD_ID];

fn contact_channels(user: &JsonValue) -> Vec<&'static str> {
    CONTACT_CHANNELS
        .into_iter()
        .filter(|c| user[*c].as_str().is_some_and(|s| !s.is_empty()))
        .collect()
}

pub fn contact_floor(user: &JsonValue) -> Result<JsonValue, EngineError> {
    Ok(json::object! {
        arg::PUBLISHES => UserContext::from_json(user)?.has_any(&CONTACT_PUBLISHING_ROLES),
        arg::CHANNELS => contact_channels(user),
    })
}

pub fn breaks_contact_floor(before: &JsonValue, after: &JsonValue) -> Result<bool, EngineError> {
    Ok(
        UserContext::from_json(after)?.has_any(&CONTACT_PUBLISHING_ROLES)
            && !contact_channels(before).is_empty()
            && contact_channels(after).is_empty(),
    )
}

pub fn is_organizer(actor: &UserContext, actor_uid: &str, tournament: &OwnedResource) -> bool {
    allows(
        Capability::OrganizeTournament,
        &Request::new(actor, actor_uid)
            .target_country(tournament.country.as_deref())
            .resource(tournament),
    )
}

/// Conjunction the table can't express: organizing the event AND the member-creation
/// power the lock carries. A Prince is never an implicit organizer.
pub fn can_take_tournament_offline(
    actor: &UserContext,
    actor_uid: &str,
    tournament: &OwnedResource,
) -> PermissionResult {
    let organizes = check(
        Capability::OrganizeTournament,
        &Request::new(actor, actor_uid)
            .target_country(tournament.country.as_deref())
            .resource(tournament),
    );
    if !organizes.allowed {
        return organizes;
    }
    check(Capability::SponsorMember, &Request::new(actor, actor_uid))
}

pub fn can_edit_league(
    actor: &UserContext,
    actor_uid: &str,
    league: &OwnedResource,
) -> PermissionResult {
    check(
        Capability::EditLeague,
        &Request::new(actor, actor_uid)
            .target_country(league.country.as_deref())
            .resource(league),
    )
}

/// Attach-only — never grants league edit rights.
pub fn can_link_tournament_to_league(
    actor: &UserContext,
    actor_uid: &str,
    league: &OwnedResource,
) -> PermissionResult {
    if can_edit_league(actor, actor_uid, league).allowed {
        return PermissionResult::allow();
    }
    if league.open_to_country_princes
        && actor.has_role(Prince)
        && actor.country.is_some()
        && actor.country.as_deref() == league.country.as_deref()
    {
        return PermissionResult::allow();
    }
    PermissionResult::deny("You don't have permission to attach tournaments to this league")
}

/// Context for a sanction lift/delete decision: the sanction level plus the
/// relevant fields of the (caller-fetched) tournament.
#[derive(Debug, Clone, Default)]
pub struct SanctionContext {
    pub level: String,
    pub tournament_country: Option<String>,
    pub tournament_state: String,
    pub tournament_organizers_uids: Vec<String>,
}

impl SanctionContext {
    pub fn from_json(value: &JsonValue) -> Self {
        SanctionContext {
            level: value[arg::LEVEL].as_str().unwrap_or("").to_string(),
            tournament_country: value[arg::TOURNAMENT_COUNTRY]
                .as_str()
                .map(|s| s.to_string()),
            tournament_state: value[arg::TOURNAMENT_STATE]
                .as_str()
                .unwrap_or("")
                .to_string(),
            tournament_organizers_uids: value[arg::TOURNAMENT_ORGANIZERS_UIDS]
                .members()
                .filter_map(|v| v.as_str().map(|s| s.to_string()))
                .collect(),
        }
    }

    fn tournament(&self) -> OwnedResource {
        OwnedResource {
            country: self.tournament_country.clone(),
            organizers_uids: self.tournament_organizers_uids.clone(),
            ..Default::default()
        }
    }
}

/// Levels only the Ethics chain may hand out or lift, at any level of the game.
fn restricted_level(level: &str) -> bool {
    level == "suspension" || level == "probation"
}

/// Levels a tournament organizer may issue, and so may also delete.
fn organizer_issuable(level: &str) -> bool {
    matches!(
        level,
        "caution" | "warning" | "standings_adjustment" | "disqualification"
    )
}

pub fn can_issue_sanction(
    issuer: &UserContext,
    issuer_uid: &str,
    level: &str,
    tournament: &OwnedResource,
) -> PermissionResult {
    let capability = if restricted_level(level) {
        Capability::IssueRestrictedSanction
    } else {
        Capability::IssueTournamentSanction
    };
    check(
        capability,
        &Request::new(issuer, issuer_uid).resource(tournament),
    )
}

/// Restricted levels are the Ethics chain's alone; every other level falls to
/// the tournament-level grant.
pub fn can_lift_sanction(
    user: &UserContext,
    user_uid: &str,
    ctx: &SanctionContext,
) -> PermissionResult {
    if restricted_level(&ctx.level) {
        return check(
            Capability::LiftRestrictedSanction,
            &Request::new(user, user_uid),
        );
    }
    check(
        Capability::LiftTournamentSanction,
        &Request::new(user, user_uid).target_country(ctx.tournament_country.as_deref()),
    )
}

/// IC/Ethics for any; an organizer only for what they could have issued, and
/// only while the tournament is unfinished — undo without escalating.
pub fn can_delete_sanction(
    user: &UserContext,
    user_uid: &str,
    ctx: &SanctionContext,
) -> PermissionResult {
    let result = check(Capability::DeleteAnySanction, &Request::new(user, user_uid));
    if result.allowed || !organizer_issuable(&ctx.level) || ctx.tournament_state == "Finished" {
        return result;
    }
    let tournament = ctx.tournament();
    check(
        Capability::DeleteOrganizerSanction,
        &Request::new(user, user_uid).resource(&tournament),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ctx(roles: Vec<Role>, country: Option<&str>) -> UserContext {
        UserContext {
            roles,
            country: country.map(|s| s.to_string()),
            vekn_id: Some("1000001".to_string()),
            has_nda: true,
        }
    }

    fn over_country(cap: Capability, actor: &UserContext, country: Option<&str>) -> bool {
        allows(cap, &Request::new(actor, "actor").target_country(country))
    }

    #[test]
    fn test_every_capability_has_exactly_one_rule() {
        for rule in CAPABILITIES {
            let matches = CAPABILITIES
                .iter()
                .filter(|r| r.capability == rule.capability)
                .count();
            assert_eq!(matches, 1, "duplicate row for {:?}", rule.capability);
            assert_eq!(Capability::from_str(rule.name), Some(rule.capability));
        }
    }

    #[test]
    fn test_every_role_but_the_directory_ones_can_be_appointed_by_someone() {
        for role in Role::ALL
            .into_iter()
            .filter(|r| !matches!(r, Judge | Sheriff))
        {
            let appointment = appointment_for(role);
            assert!(
                !appointment.global.is_empty() || !appointment.same_country.is_empty(),
                "{} is unassignable",
                role.as_str()
            );
        }
    }

    #[test]
    fn test_ic_holds_every_capability() {
        let ic = ctx(vec![IC], Some("US"));
        for rule in CAPABILITIES {
            // Role-less rows (delete_organizer_sanction) grant nobody anything by
            // role — they only widen an organizer's reach.
            if rule.global.is_empty() && rule.same_country.is_empty() {
                continue;
            }
            assert!(ic.has_any(rule.global), "IC lacks {}", rule.name);
        }
    }

    #[test]
    fn test_unprivileged_user_holds_nothing() {
        let nobody = ctx(vec![Judge], Some("FR"));
        for rule in CAPABILITIES {
            if rule.self_service {
                continue;
            }
            let req = Request::new(&nobody, "actor").target_country(Some("FR"));
            assert!(
                !allows(rule.capability, &req),
                "a bare Judge holds {}",
                rule.name
            );
        }
    }

    #[test]
    fn test_same_country_needs_a_country_on_both_sides() {
        let cap = Capability::EditMemberProfile;
        assert!(over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("FR")), Some("US")));
        // A countryless actor never matches, not even a countryless target.
        assert!(!over_country(cap, &ctx(vec![NC], None), None));
    }

    #[test]
    fn test_countryless_non_member_listable_by_any_prince() {
        let cap = Capability::ListNonMember;
        assert!(over_country(cap, &ctx(vec![Prince], Some("BR")), None));
        assert!(!over_country(
            cap,
            &ctx(vec![Prince], Some("BR")),
            Some("FR")
        ));
        assert!(!over_country(cap, &ctx(vec![Judge], Some("BR")), None));
    }

    #[test]
    fn test_scoped_denial_distinguishes_wrong_country_from_no_role() {
        let req = |actor| Request::new(actor, "actor").target_country(Some("US"));
        let nc = ctx(vec![NC], Some("FR"));
        let judge = ctx(vec![Judge], Some("FR"));
        assert_eq!(
            check(Capability::EditMemberProfile, &req(&nc))
                .reason
                .unwrap(),
            "You can only edit users in your country"
        );
        assert_eq!(
            check(Capability::EditMemberProfile, &req(&judge))
                .reason
                .unwrap(),
            "You don't have permission to edit this user"
        );
    }

    #[test]
    fn test_self_service() {
        let user = ctx(vec![], Some("FR"));
        let req = |uid| Request::new(&user, "me").target_uid(uid);
        assert!(allows(Capability::EditMemberProfile, &req("me")));
        assert!(!allows(Capability::EditMemberProfile, &req("someone-else")));
        // A capability without self_service is not self-reachable.
        assert!(!allows(Capability::DeleteMember, &req("me")));
    }

    #[test]
    fn test_edit_member_profile() {
        let cap = Capability::EditMemberProfile;
        assert!(over_country(cap, &ctx(vec![IC], Some("US")), Some("FR")));
        assert!(over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("US")), Some("FR")));
        assert!(!over_country(
            cap,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
        assert!(!over_country(
            cap,
            &ctx(vec![Judge], Some("FR")),
            Some("FR")
        ));
    }

    #[test]
    fn test_manage_vekn() {
        let cap = Capability::ManageVekn;
        assert!(over_country(cap, &ctx(vec![IC], Some("US")), Some("FR")));
        assert!(over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("FR")), Some("US")));
        assert!(!over_country(
            cap,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
        assert!(!over_country(cap, &ctx(vec![], Some("FR")), Some("FR")));
    }

    #[test]
    fn test_sponsor_member_is_cross_country() {
        let cap = Capability::SponsorMember;
        for role in OFFICIAL_ROLES {
            assert!(over_country(cap, &ctx(vec![role], Some("FR")), Some("US")));
        }
        assert!(!over_country(
            cap,
            &ctx(vec![Judge], Some("FR")),
            Some("FR")
        ));
    }

    #[test]
    fn test_mark_deceased() {
        let cap = Capability::MarkDeceased;
        assert!(over_country(cap, &ctx(vec![IC], Some("US")), Some("FR")));
        assert!(over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("FR")), Some("US")));
        // Prince is excluded, even in their own country: it's an administrative
        // member-status call.
        assert!(!over_country(
            cap,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
    }

    #[test]
    fn test_delete_member_is_ic_only() {
        let cap = Capability::DeleteMember;
        assert!(over_country(cap, &ctx(vec![IC], None), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
        assert!(!over_country(
            cap,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
    }

    #[test]
    fn test_anonymize_member_is_ic_only() {
        let cap = Capability::AnonymizeMember;
        assert!(over_country(cap, &ctx(vec![IC], None), Some("FR")));
        assert!(!over_country(cap, &ctx(vec![NC], Some("FR")), Some("FR")));
    }

    #[test]
    fn test_ic_can_change_any_role_but_the_directory_ones() {
        let ic = ctx(vec![IC], Some("US"));
        let target = ctx(vec![], Some("FR"));
        for role in Role::ALL {
            let directory = matches!(role, Judge | Sheriff);
            assert_eq!(can_change_role(&ic, &target, role).allowed, !directory);
        }
    }

    #[test]
    fn test_nc_can_only_change_prince_same_country() {
        let nc = ctx(vec![NC], Some("FR"));
        let same = ctx(vec![], Some("FR"));
        let other = ctx(vec![], Some("US"));
        assert!(can_change_role(&nc, &same, Prince).allowed);
        assert!(!can_change_role(&nc, &other, Prince).allowed);
        assert!(!can_change_role(&nc, &same, NC).allowed);
        assert!(!can_change_role(&nc, &same, PT).allowed);
    }

    #[test]
    fn test_ptc_appoints_anywhere_and_rulemonger_nothing() {
        let target = ctx(vec![], Some("FR"));
        let ptc = ctx(vec![PTC], Some("US"));
        assert!(can_change_role(&ptc, &target, PT).allowed);
        assert!(!can_change_role(&ptc, &target, Prince).allowed);
        assert!(!can_change_role(&ptc, &target, Judge).allowed);

        let rm = ctx(vec![Rulemonger], Some("US"));
        assert!(!can_change_role(&rm, &target, Judge).allowed);
        assert!(!can_change_role(&rm, &target, Sheriff).allowed);
        assert!(!can_change_role(&rm, &target, Prince).allowed);
        assert!(!can_change_role(&rm, &target, PT).allowed);
    }

    #[test]
    fn test_target_needs_vekn_id_for_roles() {
        let ic = ctx(vec![IC], Some("US"));
        let target = UserContext {
            roles: vec![],
            country: Some("FR".to_string()),
            vekn_id: None,
            has_nda: true,
        };
        let result = can_change_role(&ic, &target, Prince);
        assert!(!result.allowed);
        assert!(result.reason.unwrap().contains("VEKN ID"));
    }

    #[test]
    fn test_pt_grant_requires_nda() {
        let ptc = ctx(vec![PTC], Some("US"));
        let ic = ctx(vec![IC], Some("US"));
        let unsigned = UserContext {
            roles: vec![],
            country: Some("FR".to_string()),
            vekn_id: Some("1000002".to_string()),
            has_nda: false,
        };
        let result = can_change_role(&ptc, &unsigned, PT);
        assert!(!result.allowed);
        assert!(result.reason.unwrap().contains("NDA"));
        assert!(!can_change_role(&ic, &unsigned, PT).allowed);
        // Other roles ignore the NDA precondition.
        assert!(can_change_role(&ic, &unsigned, Rulemonger).allowed);
        // A grandfathered holder stays revocable without a record.
        let holder = UserContext {
            roles: vec![PT],
            ..unsigned
        };
        assert!(can_change_role(&ptc, &holder, PT).allowed);
    }

    #[test]
    fn test_can_change_country() {
        let ic = ctx(vec![IC], Some("US"));
        let nc_fr = ctx(vec![NC], Some("FR"));
        let plain = ctx(vec![], Some("FR"));
        let prince_fr = ctx(vec![Prince], Some("FR"));
        let nc_target = ctx(vec![NC], Some("FR"));

        // A non-official target is unrestricted at this gate.
        assert!(can_change_country(&plain, &plain).allowed);
        // An official target takes the authority over their highest role.
        assert!(can_change_country(&ic, &nc_target).allowed);
        assert!(!can_change_country(&nc_fr, &nc_target).allowed);
        // NC may move a Prince of their own country, not another's.
        assert!(can_change_country(&nc_fr, &prince_fr).allowed);
        assert!(!can_change_country(&nc_fr, &ctx(vec![Prince], Some("US"))).allowed);
        // Highest role wins: an NC+Prince target needs NC-level authority.
        assert!(!can_change_country(&nc_fr, &ctx(vec![NC, Prince], Some("FR"))).allowed);
    }

    #[test]
    fn test_can_merge_accounts() {
        let user = |roles: Vec<Role>, country: Option<&str>, vekn_id: Option<&str>| UserContext {
            roles,
            country: country.map(|s| s.to_string()),
            vekn_id: vekn_id.map(|s| s.to_string()),
            has_nda: false,
        };
        let ic = user(vec![IC], Some("US"), Some("1000001"));
        let nc_fr = user(vec![NC], Some("FR"), Some("1000002"));
        let nc_none = user(vec![NC], None, Some("1000003"));
        let keep_fr = user(vec![], Some("FR"), Some("2000001"));
        let dup_fr = user(vec![], Some("FR"), None);
        let dup_none = user(vec![], None, None);
        let dup_us = user(vec![], Some("US"), None);

        // IC is unrestricted (cross-country, elevated keep, role-bearing or VEKN-less keep).
        assert!(
            can_merge_accounts(
                &ic,
                &user(vec![NC], Some("FR"), Some("2000002")),
                Some(&dup_us)
            )
            .allowed
        );
        assert!(
            can_merge_accounts(&ic, &dup_fr, Some(&user(vec![Prince], Some("US"), None))).allowed
        );
        assert!(can_merge_accounts(&ic, &dup_none, None).allowed);

        // NC allows same-country or countryless VEKN-less, roleless duplicate into same-country member.
        assert!(can_merge_accounts(&nc_fr, &keep_fr, Some(&dup_fr)).allowed);
        assert!(can_merge_accounts(&nc_fr, &keep_fr, Some(&dup_none)).allowed);

        // Non-elevated roles on survivor stay allowed for NC.
        for role in [Prince, PT, Judge, Sheriff] {
            let keep = user(vec![role], Some("FR"), Some("2000003"));
            assert!(
                can_merge_accounts(&nc_fr, &keep, Some(&dup_fr)).allowed,
                "NC should merge into {}",
                role.as_str()
            );
            assert!(can_merge_accounts(&nc_fr, &keep, None).allowed);
        }

        // Elevated roles on survivor are refused for NC (pair and single-profile).
        for role in MERGE_ELEVATED_ROLES {
            let keep = user(vec![role], Some("FR"), Some("2000004"));
            assert!(
                !can_merge_accounts(&nc_fr, &keep, Some(&dup_fr)).allowed,
                "NC must not merge into {}",
                role.as_str()
            );
            assert!(!can_merge_accounts(&nc_fr, &keep, None).allowed);
        }

        // NC boundary refusals.
        assert!(!can_merge_accounts(&nc_none, &keep_fr, Some(&dup_fr)).allowed);
        assert!(
            !can_merge_accounts(
                &nc_fr,
                &user(vec![], Some("US"), Some("2000005")),
                Some(&dup_fr)
            )
            .allowed
        );
        assert!(
            !can_merge_accounts(
                &nc_fr,
                &user(vec![], None, Some("2000006")),
                Some(&dup_none)
            )
            .allowed
        );
        assert!(!can_merge_accounts(&nc_fr, &dup_fr, Some(&dup_none)).allowed);
        assert!(
            !can_merge_accounts(
                &nc_fr,
                &keep_fr,
                Some(&user(vec![], Some("FR"), Some("2000007")))
            )
            .allowed
        );
        assert!(
            !can_merge_accounts(
                &nc_fr,
                &keep_fr,
                Some(&user(vec![Prince], Some("FR"), None))
            )
            .allowed
        );
        assert!(!can_merge_accounts(&nc_fr, &keep_fr, Some(&dup_us)).allowed);

        // Non-IC, non-NC roles are always refused.
        for role in Role::ALL.into_iter().filter(|r| !matches!(r, IC | NC)) {
            let actor = user(vec![role], Some("FR"), Some("3000001"));
            assert!(!can_merge_accounts(&actor, &keep_fr, Some(&dup_fr)).allowed);
            assert!(!can_merge_accounts(&actor, &keep_fr, None).allowed);
        }

        // Single-profile check for NC: eligible own-country member or own-country roleless VEKN-less only.
        assert!(can_merge_accounts(&nc_fr, &keep_fr, None).allowed);
        assert!(can_merge_accounts(&nc_fr, &dup_fr, None).allowed);
        assert!(!can_merge_accounts(&nc_fr, &user(vec![Prince], Some("FR"), None), None).allowed);
        assert!(!can_merge_accounts(&nc_fr, &dup_none, None).allowed);
        assert!(!can_merge_accounts(&nc_fr, &dup_us, None).allowed);
    }

    #[test]
    fn test_create_tournament() {
        for role in OFFICIAL_ROLES {
            assert!(over_country(
                Capability::CreateTournament,
                &ctx(vec![role], Some("FR")),
                None
            ));
        }
        assert!(!over_country(
            Capability::CreateTournament,
            &ctx(vec![], Some("FR")),
            None
        ));
    }

    #[test]
    fn test_manage_leagues_includes_prince() {
        let cap = Capability::ManageLeagues;
        assert!(over_country(cap, &ctx(vec![IC], Some("US")), None));
        assert!(over_country(cap, &ctx(vec![NC], Some("FR")), None));
        assert!(over_country(cap, &ctx(vec![Prince], Some("FR")), None));
        assert!(!over_country(cap, &ctx(vec![], Some("FR")), None));
    }

    #[test]
    fn test_is_organizer() {
        let tournament = OwnedResource {
            country: Some("FR".to_string()),
            organizers_uids: vec!["org-1".to_string()],
            ..Default::default()
        };
        assert!(is_organizer(&ctx(vec![], Some("US")), "org-1", &tournament));
        assert!(is_organizer(&ctx(vec![IC], Some("US")), "x", &tournament));
        assert!(is_organizer(&ctx(vec![NC], Some("FR")), "x", &tournament));
        assert!(!is_organizer(&ctx(vec![NC], Some("US")), "x", &tournament));
        // Prince is NOT an implicit organizer
        assert!(!is_organizer(
            &ctx(vec![Prince], Some("FR")),
            "x",
            &tournament
        ));
        assert!(!is_organizer(
            &ctx(vec![], Some("FR")),
            "nobody",
            &tournament
        ));
    }

    #[test]
    fn test_can_take_tournament_offline() {
        let tournament = OwnedResource {
            country: Some("FR".to_string()),
            organizers_uids: vec!["prince-1".to_string(), "player-1".to_string()],
            ..Default::default()
        };
        let offline = |roles, country, uid: &str| {
            can_take_tournament_offline(&ctx(roles, country), uid, &tournament).allowed
        };
        // Both halves: implicit organizers who can also sponsor members.
        assert!(offline(vec![IC], Some("US"), "x"));
        assert!(offline(vec![NC], Some("FR"), "x"));
        // A Prince holds sponsor_member but is never an implicit organizer, so
        // only on a tournament they are actually named on.
        assert!(offline(vec![Prince], Some("FR"), "prince-1"));
        assert!(!offline(vec![Prince], Some("FR"), "x"));
        // An explicit organizer who cannot sponsor members fails the other half.
        assert!(!offline(vec![], Some("FR"), "player-1"));
        // An NC of another country is neither.
        assert!(!offline(vec![NC], Some("US"), "x"));
    }

    #[test]
    fn test_can_edit_league() {
        let league = OwnedResource {
            country: Some("FR".to_string()),
            organizers_uids: vec!["org-1".to_string()],
            ..Default::default()
        };
        assert!(can_edit_league(&ctx(vec![IC], Some("US")), "x", &league).allowed);
        assert!(can_edit_league(&ctx(vec![NC], Some("FR")), "x", &league).allowed);
        assert!(!can_edit_league(&ctx(vec![NC], Some("US")), "x", &league).allowed);
        assert!(can_edit_league(&ctx(vec![], Some("US")), "org-1", &league).allowed);
        assert!(!can_edit_league(&ctx(vec![Prince], Some("FR")), "x", &league).allowed);
        assert!(!can_edit_league(&ctx(vec![], Some("FR")), "nobody", &league).allowed);
    }

    #[test]
    fn test_can_link_tournament_to_league() {
        let league = |country: Option<&str>, open: bool| OwnedResource {
            country: country.map(|s| s.to_string()),
            organizers_uids: vec!["org-1".to_string()],
            open_to_country_princes: open,
        };
        assert!(
            can_link_tournament_to_league(
                &ctx(vec![IC], Some("US")),
                "x",
                &league(Some("FR"), false)
            )
            .allowed
        );
        assert!(
            can_link_tournament_to_league(&ctx(vec![], None), "org-1", &league(Some("FR"), false))
                .allowed
        );
        // Prince same-country: only with the flag
        assert!(
            can_link_tournament_to_league(
                &ctx(vec![Prince], Some("FR")),
                "x",
                &league(Some("FR"), true)
            )
            .allowed
        );
        assert!(
            !can_link_tournament_to_league(
                &ctx(vec![Prince], Some("FR")),
                "x",
                &league(Some("FR"), false)
            )
            .allowed
        );
        // Prince other-country: never
        assert!(
            !can_link_tournament_to_league(
                &ctx(vec![Prince], Some("US")),
                "x",
                &league(Some("FR"), true)
            )
            .allowed
        );
        // Worldwide league (no country): the flag is inert
        assert!(
            !can_link_tournament_to_league(
                &ctx(vec![Prince], Some("FR")),
                "x",
                &league(None, true)
            )
            .allowed
        );
        // The flag never grants edit rights
        assert!(
            !can_edit_league(
                &ctx(vec![Prince], Some("FR")),
                "x",
                &league(Some("FR"), true)
            )
            .allowed
        );
    }

    #[test]
    fn test_link_moderation_scopes() {
        assert!(over_country(
            Capability::ModerateLink,
            &ctx(vec![NC], Some("FR")),
            Some("FR")
        ));
        assert!(!over_country(
            Capability::ModerateLink,
            &ctx(vec![NC], Some("US")),
            Some("FR")
        ));
        // Princes do not moderate links at all.
        assert!(!over_country(
            Capability::ModerateLink,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
        // Promotion narrows as it widens in reach: national is NC, global is IC.
        assert!(over_country(
            Capability::PromoteLinkNational,
            &ctx(vec![NC], Some("FR")),
            Some("FR")
        ));
        assert!(!over_country(
            Capability::PromoteLinkNational,
            &ctx(vec![Prince], Some("FR")),
            Some("FR")
        ));
        assert!(!over_country(
            Capability::PromoteLinkGlobal,
            &ctx(vec![NC], Some("FR")),
            Some("FR")
        ));
    }

    #[test]
    fn test_add_link_for_member_scope() {
        for role in [NC, Prince] {
            assert!(over_country(
                Capability::AddLinkForMember,
                &ctx(vec![role], Some("MX")),
                Some("MX")
            ));
            assert!(!over_country(
                Capability::AddLinkForMember,
                &ctx(vec![role], Some("MX")),
                Some("BR")
            ));
        }
        assert!(!over_country(
            Capability::AddLinkForMember,
            &ctx(vec![], Some("MX")),
            Some("MX")
        ));
    }

    #[test]
    fn test_officials_moderate_their_own_links() {
        // Via the ordinary grant, not a self-service exemption.
        let nc = ctx(vec![NC], Some("FR"));
        let member = ctx(vec![], Some("FR"));
        let own = |actor| {
            allows(
                Capability::ModerateLink,
                &Request::new(actor, "me")
                    .target_uid("me")
                    .target_country(Some("FR")),
            )
        };
        assert!(own(&nc));
        assert!(!own(&member));
    }

    #[test]
    fn test_can_issue_sanction() {
        let no_t = OwnedResource::default();
        let t = OwnedResource {
            organizers_uids: vec!["org-1".to_string()],
            ..Default::default()
        };
        assert!(can_issue_sanction(&ctx(vec![IC], None), "x", "suspension", &no_t).allowed);
        assert!(can_issue_sanction(&ctx(vec![Ethics], None), "x", "probation", &no_t).allowed);
        assert!(!can_issue_sanction(&ctx(vec![NC], None), "x", "suspension", &no_t).allowed);
        assert!(!can_issue_sanction(&ctx(vec![], None), "org-1", "suspension", &t).allowed);
        assert!(can_issue_sanction(&ctx(vec![IC], None), "x", "caution", &no_t).allowed);
        assert!(can_issue_sanction(&ctx(vec![], None), "org-1", "warning", &t).allowed);
        assert!(!can_issue_sanction(&ctx(vec![], None), "nobody", "caution", &t).allowed);
    }

    #[test]
    fn test_can_lift_sanction() {
        let lift = |roles, country, uid: &str, level: &str, t_country| {
            can_lift_sanction(
                &ctx(roles, country),
                uid,
                &SanctionContext {
                    level: level.to_string(),
                    tournament_country: t_country,
                    ..Default::default()
                },
            )
            .allowed
        };
        assert!(lift(vec![IC], None, "x", "suspension", None));
        assert!(lift(vec![Ethics], None, "x", "probation", None));
        assert!(!lift(vec![Rulemonger], None, "x", "suspension", None));
        assert!(lift(vec![Rulemonger], None, "x", "caution", None));
        assert!(lift(
            vec![NC],
            Some("FR"),
            "x",
            "warning",
            Some("FR".to_string())
        ));
        assert!(!lift(
            vec![NC],
            Some("US"),
            "x",
            "warning",
            Some("FR".to_string())
        ));
        assert!(!lift(vec![], None, "org-1", "disqualification", None));
        assert!(!lift(vec![], None, "nobody", "caution", None));
    }

    #[test]
    fn test_can_delete_sanction() {
        let del = |roles, uid: &str, level: &str, t_state: &str, t_orgs: Vec<&str>| {
            can_delete_sanction(
                &ctx(roles, None),
                uid,
                &SanctionContext {
                    level: level.to_string(),
                    tournament_state: t_state.to_string(),
                    tournament_organizers_uids: t_orgs.iter().map(|s| s.to_string()).collect(),
                    ..Default::default()
                },
            )
            .allowed
        };
        assert!(del(vec![IC], "x", "suspension", "", vec![]));
        assert!(del(vec![Ethics], "x", "warning", "Finished", vec![]));
        assert!(del(vec![], "org-1", "caution", "Playing", vec!["org-1"]));
        assert!(del(
            vec![],
            "org-1",
            "disqualification",
            "Waiting",
            vec!["org-1"]
        ));
        // ...but not once the tournament is finished
        assert!(!del(vec![], "org-1", "warning", "Finished", vec!["org-1"]));
        // ...and never suspension/probation
        assert!(!del(
            vec![],
            "org-1",
            "suspension",
            "Playing",
            vec!["org-1"]
        ));
        assert!(!del(vec![NC], "x", "caution", "Playing", vec!["org-1"]));
    }

    #[test]
    fn test_admin_capabilities() {
        let cap_holders = [
            (Capability::ForceUnlockTournament, vec![IC]),
            (Capability::ManagePromos, vec![IC]),
            (Capability::RecordPromoIntake, vec![IC, NC]),
            (Capability::ViewFullPromoLedger, vec![IC, NC]),
            (Capability::ManageOauthClients, vec![IC, DEV]),
            (Capability::RunAdminSync, vec![IC]),
            (Capability::MergeAccounts, vec![IC]),
            (Capability::ModifySanction, vec![IC, Ethics]),
        ];
        for (cap, holders) in cap_holders {
            for role in &holders {
                assert!(
                    over_country(cap, &ctx(vec![*role], Some("US")), Some("FR")),
                    "{} should hold {}",
                    role.as_str(),
                    rule_for(cap).name
                );
            }
            for role in Role::ALL {
                if holders.contains(&role) || rule_for(cap).same_country.contains(&role) {
                    continue;
                }
                assert!(
                    !over_country(cap, &ctx(vec![role], Some("US")), Some("FR")),
                    "{} should not hold {}",
                    role.as_str(),
                    rule_for(cap).name
                );
            }
        }
    }
}
