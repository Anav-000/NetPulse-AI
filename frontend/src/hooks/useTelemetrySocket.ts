import { useCallback, useEffect, useRef } from 'react'
import { useNocStore } from '../store/nocStore'
import type { WsTelemetryMessage } from '../types/api'

const BACKOFF_MS = [1000, 2000, 4000, 8000, 15000] as const

function buildWsUrl(): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/ws/telemetry`
}

export function useTelemetrySocket() {
  const wsRef = useRef<WebSocket | null>(null)
  const retryIdxRef = useRef(0)
  const timerRef = useRef<number | null>(null)
  const unmountedRef = useRef(false)

  const setWsState = useNocStore((s) => s.setWsState)
  const applyWsMessage = useNocStore((s) => s.applyWsMessage)

  const sendResync = useCallback(() => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send('resync')
    }
  }, [])

  useEffect(() => {
    unmountedRef.current = false

    const connect = () => {
      if (unmountedRef.current) return
      setWsState(retryIdxRef.current === 0 ? 'connecting' : 'reconnecting')

      let socket: WebSocket
      try {
        socket = new WebSocket(buildWsUrl())
      } catch {
        setWsState('disconnected')
        scheduleReconnect()
        return
      }
      wsRef.current = socket

      socket.onopen = () => {
        if (unmountedRef.current) {
          socket.close()
          return
        }
        retryIdxRef.current = 0
        setWsState('connected')
      }

      socket.onmessage = (event: MessageEvent<string>) => {
        try {
          const parsed = JSON.parse(event.data) as WsTelemetryMessage
          applyWsMessage(parsed)
        } catch {
          // ignore malformed frame without crashing dashboard
        }
      }

      socket.onerror = () => {
        // onclose always follows and schedules reconnect
      }

      socket.onclose = () => {
        if (wsRef.current === socket) {
          wsRef.current = null
        }
        if (unmountedRef.current) return
        setWsState('reconnecting')
        scheduleReconnect()
      }
    }

    const scheduleReconnect = () => {
      if (unmountedRef.current) return
      const delay = BACKOFF_MS[Math.min(retryIdxRef.current, BACKOFF_MS.length - 1)]
      retryIdxRef.current += 1
      timerRef.current = window.setTimeout(connect, delay)
    }

    connect()

    return () => {
      unmountedRef.current = true
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current)
        timerRef.current = null
      }
      if (wsRef.current) {
        const ws = wsRef.current
        wsRef.current = null
        ws.onopen = null
        ws.onmessage = null
        ws.onerror = null
        ws.onclose = null
        ws.close()
      }
    }
  }, [applyWsMessage, setWsState])

  return { sendResync }
}
