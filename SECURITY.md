# Security

This development CLI is intended for a trusted local machine and explicitly authorized HTTP Foundry servers. Keep all published proxy and PAC ports on loopback. Do not configure an open proxy, ignore no-store, intercept TLS or install root certificates.

HTTPS caching is unsupported by the initial architecture. Cache authorization, request scheme/host enforcement and generated configuration need integration validation before production use.

Never commit server addresses, cookies, authentication tokens, browser settings, logs or cached assets. LocalMaterials contains original private inputs and is ignored. Review diagnostics before sharing them.

The working experimental installation is outside this repository. Never stop it, alter its settings, delete its volumes or adopt it without authorization and a cache-preserving migration plan. Browser/system proxy changes and privileged software installation also require specific authorization.

No public security reporting channel or release is configured. Arrange a private channel before sharing sensitive details.
