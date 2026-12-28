# Nomad 2.1.1; raw_exec vertraut dem anmeldenden Benutzer, kein Administrator.
data_dir = @DATEN@
bind_addr = "127.0.0.1"
acl {
  enabled = true
}
client {
  enabled = true
  servers = [@SERVER@]
  meta {
    ks_klon = @KLON@
    ks_arbeit = @ARBEIT@
    ks_python = @PYTHON@
  }
}
plugin "raw_exec" {
  config {
    enabled = true
  }
}
