ssh_user = "archon-rehearsal"
ssh_key = "~/.orbstack/ssh/id_ed25519"
ssh_strict_host_key_checking = "no"
ssh_known_hosts_file = "/dev/null"

name = "archon"
stage = "rehearsal"
domain = "archon.rehearsal.internal"
backend_port = 8007
bot_port = 9007
api_port = 7007
public_api = True

environment = "production"
app_name = "Archon Rehearsal"
twda_push = False
judge_sync = "true"
backend_env_extra = {"DB_POOL_MAX_SIZE": 8}
public_api_env_extra = {}
