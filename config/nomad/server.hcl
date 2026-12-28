# Nomad 2.1.1, ausschliesslich Benutzerkonto; HTTP/Serf bleiben oertlich.
data_dir = @DATEN@
bind_addr = "127.0.0.1"
advertise {
  http = "127.0.0.1"
  rpc = @RPC_IP@
  serf = "127.0.0.1"
}
acl {
  enabled = true
}
server {
  enabled = true
  bootstrap_expect = 1
  # Quelle P2: 17,5-27,8 s Ausfall-Erkennung; kurze Aussetzer koennen neu zuteilen.
  min_heartbeat_ttl = "10s"
  heartbeat_grace = "10s"
  # Quelle Bauplan: Ergebnisse nach Steuerrechner-Ausfall wiederfinden.
  job_gc_threshold = "720h"
  batch_eval_gc_threshold = "720h"
}
client {
  enabled = false
}
