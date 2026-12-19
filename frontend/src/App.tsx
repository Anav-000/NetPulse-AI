import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense, useState } from 'react'
import { AppShell } from './components/layout/AppShell'
import { LoadingState } from './components/ui/Primitives'
import { useTelemetrySocket } from './hooks/useTelemetrySocket'
import { useNocStore } from './store/nocStore'

const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
)
const IncidentsPage = lazy(() =>
  import('./pages/IncidentsPage').then((m) => ({ default: m.IncidentsPage })),
)
const SelfHealingPage = lazy(() =>
  import('./pages/SelfHealingPage').then((m) => ({ default: m.SelfHealingPage })),
)
const BenchmarksPage = lazy(() =>
  import('./pages/BenchmarksPage').then((m) => ({ default: m.BenchmarksPage })),
)

function NocAppContent() {
  const { sendResync } = useTelemetrySocket()
  const activeTab = useNocStore((s) => s.activeTab)

  return (
    <AppShell onResync={sendResync}>
      <Suspense fallback={<LoadingState label="Loading dashboard view..." />}>
        {activeTab === 'overview' && <OverviewPage />}
        {activeTab === 'incidents' && <IncidentsPage />}
        {activeTab === 'self-healing' && <SelfHealingPage />}
        {activeTab === 'benchmarks' && <BenchmarksPage />}
      </Suspense>
    </AppShell>
  )
}

export function App() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      }),
  )

  return (
    <QueryClientProvider client={queryClient}>
      <NocAppContent />
    </QueryClientProvider>
  )
}

export default App
