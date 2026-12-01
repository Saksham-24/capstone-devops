# Least-privilege policy for deployment automation and taskapi runtime
path "secret/data/taskapi/*" {
  capabilities = ["read"]
}
