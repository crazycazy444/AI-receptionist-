'use client';

import { useEffect, useState } from 'react';

interface Metrics {
  total_calls: number;
  active_calls: number;
  completed_calls: number;
  escalated_calls: number;
  failed_calls: number;
  avg_call_duration_seconds: number;
  intent_distribution: Record<string, number>;
}

interface HealthStatus {
  status: string;
  service: string;
  environment: string;
}

export default function Dashboard() {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Fetch health status
        const healthRes = await fetch(`${API_URL}/health`);
        if (healthRes.ok) {
          const healthData = await healthRes.json();
          setHealth(healthData);
        }

        // Fetch metrics
        const metricsRes = await fetch(`${API_URL}/api/metrics`);
        if (metricsRes.ok) {
          const metricsData = await metricsRes.json();
          setMetrics(metricsData);
        } else {
          setError('Unable to fetch metrics. Backend may not be running.');
        }
      } catch (err) {
        setError('Failed to connect to AI Receptionist backend. Make sure the backend is running on port 8000.');
        console.error('Error fetching data:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 5000); // Refresh every 5 seconds

    return () => clearInterval(interval);
  }, [API_URL]);

  const MetricCard = ({ title, value, subtitle, color = 'blue' }: { title: string; value: string | number; subtitle?: string; color?: string }) => {
    const colors = {
      blue: 'from-blue-500 to-blue-600',
      green: 'from-green-500 to-green-600',
      red: 'from-red-500 to-red-600',
      yellow: 'from-yellow-500 to-yellow-600',
      purple: 'from-purple-500 to-purple-600',
    };

    return (
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6 border border-gray-200 dark:border-gray-700">
        <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400 mb-2">{title}</h3>
        <div className={`text-3xl font-bold bg-gradient-to-r ${colors[color as keyof typeof colors]} bg-clip-text text-transparent`}>
          {value}
        </div>
        {subtitle && <p className="text-sm text-gray-500 dark:text-gray-500 mt-1">{subtitle}</p>}
      </div>
    );
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-b-2 border-blue-500 mx-auto mb-4"></div>
          <p className="text-gray-600 dark:text-gray-400">Loading AI Receptionist Dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      {/* Header */}
      <header className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
                AI Receptionist Dashboard
              </h1>
              <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                Real-time monitoring and metrics
              </p>
            </div>
            <div className="flex items-center space-x-4">
              {health && (
                <div className="flex items-center space-x-2">
                  <span className={`w-3 h-3 rounded-full ${health.status === 'healthy' ? 'bg-green-500' : 'bg-red-500'}`}></span>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    {health.status === 'healthy' ? 'Healthy' : 'Unhealthy'}
                  </span>
                  <span className="text-xs text-gray-500 dark:text-gray-500 px-2 py-1 bg-gray-100 dark:bg-gray-700 rounded">
                    {health.environment}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* Error Banner */}
      {error && (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
            <div className="flex">
              <svg className="h-5 w-5 text-red-400" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <div className="ml-3">
                <h3 className="text-sm font-medium text-red-800 dark:text-red-400">Connection Error</h3>
                <p className="mt-1 text-sm text-red-700 dark:text-red-300">{error}</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {metrics ? (
          <>
            {/* Overview Metrics */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
              <MetricCard
                title="Total Calls"
                value={metrics.total_calls}
                subtitle="All time"
                color="blue"
              />
              <MetricCard
                title="Active Calls"
                value={metrics.active_calls}
                subtitle="Currently in progress"
                color="green"
              />
              <MetricCard
                title="Completed"
                value={metrics.completed_calls}
                subtitle="Successfully handled"
                color="purple"
              />
              <MetricCard
                title="Escalations"
                value={metrics.escalated_calls}
                subtitle="Transferred to human"
                color="yellow"
              />
            </div>

            {/* Additional Stats */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
              <MetricCard
                title="Avg Call Duration"
                value={`${metrics.avg_call_duration_seconds.toFixed(1)}s`}
                color="blue"
              />
              <MetricCard
                title="Failed Calls"
                value={metrics.failed_calls}
                subtitle="Failed to complete"
                color="red"
              />
            </div>

            {/* Intent Distribution */}
            <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6 border border-gray-200 dark:border-gray-700">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">
                Intent Distribution
              </h3>
              {Object.keys(metrics.intent_distribution).length > 0 ? (
                <div className="space-y-4">
                  {Object.entries(metrics.intent_distribution)
                    .sort(([, a], [, b]) => b - a)
                    .map(([intent, count]) => (
                      <div key={intent}>
                        <div className="flex justify-between text-sm mb-1">
                          <span className="text-gray-700 dark:text-gray-300 capitalize">
                            {intent.replace(/_/g, ' ')}
                          </span>
                          <span className="font-medium text-gray-900 dark:text-white">{count}</span>
                        </div>
                        <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                          <div
                            className="bg-blue-500 h-2 rounded-full"
                            style={{
                              width: `${(count / Math.max(...Object.values(metrics.intent_distribution))) * 100}%`
                            }}
                          ></div>
                        </div>
                      </div>
                    ))}
                </div>
              ) : (
                <p className="text-gray-500 dark:text-gray-400 text-center py-8">
                  No intent data available yet
                </p>
              )}
            </div>

            {/* Quick Links */}
            <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-6">
              <a
                href={`${API_URL}/docs`}
                target="_blank"
                rel="noopener noreferrer"
                className="bg-blue-500 hover:bg-blue-600 text-white rounded-lg shadow-md p-6 transition-colors"
              >
                <h3 className="font-semibold mb-2">API Documentation</h3>
                <p className="text-sm text-blue-100">Interactive Swagger UI</p>
              </a>
              <a
                href={`${API_URL}/redoc`}
                target="_blank"
                rel="noopener noreferrer"
                className="bg-green-500 hover:bg-green-600 text-white rounded-lg shadow-md p-6 transition-colors"
              >
                <h3 className="font-semibold mb-2">ReDoc</h3>
                <p className="text-sm text-green-100">Alternative API docs</p>
              </a>
              <div className="bg-gray-700 dark:bg-gray-600 text-white rounded-lg shadow-md p-6">
                <h3 className="font-semibold mb-2">Grafana</h3>
                <p className="text-sm text-gray-300">http://localhost:3000</p>
              </div>
            </div>
          </>
        ) : (
          <div className="text-center py-12">
            <svg className="mx-auto h-16 w-16 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
            <h3 className="mt-4 text-lg font-medium text-gray-900 dark:text-white">No Metrics Available</h3>
            <p className="mt-2 text-gray-500 dark:text-gray-400">
              The AI Receptionist backend needs to be running to display metrics.
            </p>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="bg-white dark:bg-gray-800 border-t border-gray-200 dark:border-gray-700 mt-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <p className="text-center text-sm text-gray-500 dark:text-gray-400">
            AI Receptionist v1.0.0 • Built with FastAPI, ElevenLabs, OpenAI, and more
          </p>
        </div>
      </footer>
    </div>
  );
}
