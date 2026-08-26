"use client";

import dynamic from "next/dynamic";

const ChatInterface = dynamic(() => import("./components/ChatInterface"), {
  ssr: false,
  loading: () => (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-4xl font-bold">DevMind AI</h1>
        <p className="mt-4 text-lg text-gray-500">Loading...</p>
      </div>
    </main>
  ),
});

export default function Home() {
  return <ChatInterface />;
}