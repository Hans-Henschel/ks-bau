# Nomad 2.1.1; raw_exec vertraut dem anmeldenden Benutzer, kein Administrator.
data_dir = @DATEN@
bind_addr = "127.0.0.1"
# Eigene Ports laut E2: Server und Worker duerfen denselben Rechner nutzen.
ports {
  http = 5646
  rpc = 5647
  serf = 5648
}
# Messung 29.12., Nomad 2.1.1: ohne advertise ist localhost unsicher, Start bricht ab.
advertise {
  http = "127.0.0.1"
  rpc = "127.0.0.1"
  serf = "127.0.0.1"
}
acl {
  enabled = true
}
client {
  enabled = true
  # Messung 29.12.: bei Loopback sonst "No default interface found with matching IP";
  # mit dieser Windows-Schnittstelle lief der Client in der Messung vom 24.12.
  network_interface = "Loopback Pseudo-Interface 1"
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
