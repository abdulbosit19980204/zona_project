"use client";

import { useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { create } from "zustand";

import { useAuth } from "@/stores/auth";

import { nsi, type Item, type Page, type Section } from "./api";

type Status = "live" | "connecting" | "offline";
interface Live {
  status: Status;
  who: Record<number, { user: string; uid: number; at: number }[]>; // yozuv id → hozir ochib turganlar
  set: (s: Status) => void;
  focus: (id: number, user: string, uid: number) => void;
}

export const useLive = create<Live>()((set) => ({
  status: "connecting",
  who: {},
  set: (status) => set({ status }),
  focus: (id, user, uid) => set((s) => {
    const now = Date.now();
    const who: Live["who"] = {};
    for (const [k, list] of Object.entries(s.who)) {
      const keep = list.filter((x) => x.uid !== uid && now - x.at < 60_000);
      if (keep.length) who[Number(k)] = keep;
    }
    if (id) who[id] = [...(who[id] ?? []), { user, uid, at: now }];
    return { who };
  }),
}));

let socket: WebSocket | null = null;
export function sendFocus(section: Section, id: number) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "focus", section, id }));
}

/** Ro'yxat keshidagi bitta yozuvni yangilaydi (hamma filtrlarda). */
export function usePatchItem() {
  const qc = useQueryClient();
  return useCallback((it: Item) => {
    qc.setQueriesData<InfiniteData<Page<Item>>>({ queryKey: ["nsi", "items", it.section] }, (old) => old && ({
      ...old, pages: old.pages.map((p) => ({ ...p, results: p.results.map((x) => (x.id === it.id ? it : x)) })),
    }));
    void qc.invalidateQueries({ queryKey: ["nsi", "item", it.id] });
  }, [qc]);
}

/** Jonli kanal: boshqa xodim qarori ~1 soniyada ko'rinadi. Uzilsa — o'zi qayta ulanadi va ma'lumotni yangilaydi. */
export function useNsiLive(uid: number | undefined) {
  const qc = useQueryClient();
  const access = useAuth((s) => s.access);
  const patch = usePatchItem();
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    if (!access || !uid) return;
    let closed = false;
    let retry = 0;
    let again: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;
    let wasOpen = false;
    const soon = (section?: string) => {  // tez-tez kelgan xabarlar bitta so'rovga yig'iladi
      clearTimeout(timer.current);
      timer.current = setTimeout(() => {
        void qc.invalidateQueries({ queryKey: ["nsi", "boot"] });
        void qc.invalidateQueries({ queryKey: ["nsi", "stats"] });
        if (section) void qc.invalidateQueries({ queryKey: ["nsi", "facets", section] });
      }, 800);
    };
    const connect = () => {
      useLive.getState().set("connecting");
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/nsi/?token=${encodeURIComponent(useAuth.getState().access ?? access)}`);
      socket = ws;
      ws.onopen = () => {
        retry = 0;
        useLive.getState().set("live");
        if (wasOpen) void qc.invalidateQueries({ queryKey: ["nsi"] });  // uzilish vaqtidagi o'zgarishlar
        wasOpen = true;
        ping = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: "ping" })), 25_000);
      };
      ws.onmessage = (m) => {
        let d: { type: string; section: Section; id: number; user: string; uid: number; bulk?: boolean };
        try {
          d = JSON.parse(String(m.data));
        } catch {
          return;
        }
        if (d.type === "focus") {
          if (d.uid !== uid) useLive.getState().focus(d.id, d.user, d.uid);
        } else if (d.type === "item") {
          if (d.uid !== uid) {
            if (d.bulk) void qc.invalidateQueries({ queryKey: ["nsi", "items", d.section] });
            else nsi.item(d.id).then(patch).catch(() => undefined);
          }
          soon(d.section);
        } else if (d.type === "import") {
          void qc.invalidateQueries({ queryKey: ["nsi"] });
        }
      };
      ws.onclose = (e) => {
        clearInterval(ping);
        if (closed) return;
        useLive.getState().set("offline");
        if (e.code === 4401 || e.code === 4403) return;
        retry = Math.min(retry + 1, 5);
        again = setTimeout(connect, 1000 * 2 ** retry);
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(again);
      clearTimeout(timer.current);
      clearInterval(ping);
      socket?.close();
      socket = null;
    };
  }, [access, uid, qc, patch]);
}
