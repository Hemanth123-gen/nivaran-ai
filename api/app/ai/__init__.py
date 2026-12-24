"""AI layer: privacy shield, language detection, embeddings, classifier, model gateway and tracing.

Everything here works with no API keys (rule-based and local methods). When keys are added to .env, the gateway
uses the configured model provider first and falls back to the rules on any error or timeout.
"""
