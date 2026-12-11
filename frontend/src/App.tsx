import { useState, useEffect } from 'react'
import './App.css'

interface HealthResponse {
  status: string
  service: string
  version: string
  env: string
}

function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const response = await fetch('http://localhost:8000/health')
        if (!response.ok) throw new Error('Health check failed')
        const data = await response.json()
        setHealth(data)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error')
      } finally {
        setLoading(false)
      }
    }

    checkHealth()
  }, [])

  return (
    <div className="app">
      <header>
        <h1>🎙️ Bol UP</h1>
        <p>Voice-first AI agent for Bhojpuri, Awadhi, Braj & Bundeli dialects</p>
      </header>

      <main>
        <section className="status-card">
          <h2>Backend Status</h2>
          {loading && <p>Checking...</p>}
          {error && <p className="error">Error: {error}</p>}
          {health && (
            <div className="health-info">
              <p><strong>Status:</strong> <span className={`status-${health.status}`}>{health.status}</span></p>
              <p><strong>Service:</strong> {health.service}</p>
              <p><strong>Version:</strong> {health.version}</p>
              <p><strong>Environment:</strong> {health.env}</p>
            </div>
          )}
        </section>

        <section className="features">
          <h2>Features</h2>
          <ul>
            <li>🗣️ Multi-dialect ASR (Bhojpuri, Awadhi, Braj, Bundeli)</li>
            <li>🤖 LLM-powered intent routing & case management</li>
            <li>🔊 Regional TTS with fallback voices</li>
            <li>📞 Telephony integration (Twilio, Exotel)</li>
            <li>💬 WhatsApp & Web chat support</li>
            <li>🏛️ Government scheme lookup & grievance filing</li>
            <li>📊 Benchmark & evaluation suite</li>
          </ul>
        </section>

        <section className="links">
          <h2>Quick Links</h2>
          <ul>
            <li><a href="http://localhost:8000/docs" target="_blank" rel="noopener noreferrer">API Documentation (Swagger)</a></li>
            <li><a href="http://localhost:8000/redoc" target="_blank" rel="noopener noreferrer">API Documentation (ReDoc)</a></li>
            <li><a href="http://localhost:8001/health" target="_blank" rel="noopener noreferrer">Mock Government API</a></li>
            <li><a href="http://localhost:9090" target="_blank" rel="noopener noreferrer">Prometheus Metrics</a></li>
            <li><a href="http://localhost:3001" target="_blank" rel="noopener noreferrer">Grafana Dashboards</a></li>
          </ul>
        </section>
      </main>

      <footer>
        <p>Bol UP v1.0 — Built for regional language accessibility</p>
      </footer>
    </div>
  )
}

export default App