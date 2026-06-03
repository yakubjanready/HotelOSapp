"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Room,
  RoomEvent,
  Track,
  RemoteTrack,
  LocalTrackPublication,
} from "livekit-client";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function CallPage() {
  const { token } = useAuth();
  const router = useRouter();
  const localRef = useRef<HTMLVideoElement>(null);
  const remotesRef = useRef<HTMLDivElement>(null);
  const roomRef = useRef<Room | null>(null);
  const [status, setStatus] = useState("connecting…");
  const [callRoom, setCallRoom] = useState("");

  useEffect(() => {
    const raw = sessionStorage.getItem("hotelos.call");
    if (!raw) {
      router.replace("/dashboard");
      return;
    }
    const call = JSON.parse(raw) as { room: string; ws_url: string; token: string };
    setCallRoom(call.room);

    const room = new Room({ adaptiveStream: true, dynacast: true });
    roomRef.current = room;

    room.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
      const el = track.attach();
      if (track.kind === Track.Kind.Video) {
        el.className = "rounded-xl w-full aspect-video object-cover bg-black";
      }
      remotesRef.current?.appendChild(el);
    });
    room.on(RoomEvent.LocalTrackPublished, (pub: LocalTrackPublication) => {
      if (pub.track?.kind === Track.Kind.Video && localRef.current) {
        pub.track.attach(localRef.current);
      }
    });
    room.on(RoomEvent.Disconnected, () => setStatus("ended"));

    (async () => {
      try {
        await room.connect(call.ws_url, call.token);
        setStatus("connected");
        await room.localParticipant.enableCameraAndMicrophone();
      } catch (e) {
        setStatus("error: " + (e instanceof Error ? e.message : "failed"));
      }
    })();

    return () => {
      room.disconnect();
    };
  }, [router]);

  async function leave() {
    roomRef.current?.disconnect();
    if (callRoom && token) {
      await api("/video/end", { method: "POST", token, body: { room: callRoom } });
    }
    router.replace("/dashboard");
  }

  return (
    <main className="min-h-screen p-6">
      <div className="max-w-5xl mx-auto">
        <div className="flex items-center justify-between mb-4">
          <h1 className="font-display text-xl text-champagne">📹 {callRoom}</h1>
          <span className="text-xs text-muted">{status}</span>
        </div>
        <div ref={remotesRef} className="grid md:grid-cols-2 gap-3 min-h-[200px]" />
        <video
          ref={localRef}
          autoPlay
          muted
          playsInline
          className="fixed bottom-24 right-6 w-56 aspect-video object-cover rounded-xl bg-black shadow-soft border border-white/20"
        />
        <button
          onClick={leave}
          className="fixed bottom-6 left-1/2 -translate-x-1/2 rounded-full bg-rose-600 text-white px-7 py-3 font-semibold hover:brightness-110"
        >
          Leave call
        </button>
      </div>
    </main>
  );
}
