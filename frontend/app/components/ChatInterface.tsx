"use client";

import { useState, useEffect, useRef, useCallback } from "react";

interface Message {
  role: "user" | "assistant" | "system";
  content: string;
}

interface FileNode {
  name: string;
  path: string;
  type: "file" | "directory";
  children?: FileNode[];
}

export default function ChatInterface() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [projectPath, setProjectPath] = useState("");
  const [projectFiles, setProjectFiles] = useState<FileNode[]>([]);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState("");
  const [showSidebar, setShowSidebar] = useState(true);
  const [providers, setProviders] = useState<string[]>([]);
  const [selectedProvider, setSelectedProvider] = useState("");
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  useEffect(() => {
    fetchProviders();
    checkBackendHealth();
  }, []);

  const fetchProviders = async () => {
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/providers`);
      const data = await res.json();
      setProviders(data.providers || []);
      if (data.default) setSelectedProvider(data.default);
    } catch (e) {
      console.error("Failed to fetch providers:", e);
    }
  };

  const checkBackendHealth = async () => {
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/health`);
      const data = await res.json();
      if (data.status === "healthy") {
        addMessage("system", "Backend connected. Load a project to start.");
      }
    } catch {
      addMessage("system", "Backend unavailable. Make sure the server is running.");
    }
  };

  const addMessage = (role: Message["role"], content: string) => {
    setMessages((prev) => [...prev, { role, content }]);
  };

  const loadProject = async () => {
    if (!projectPath.trim()) return;
    
    setIsLoading(true);
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/project`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: projectPath }),
      });
      
      if (!res.ok) throw new Error("Failed to load project");
      
      const data = await res.json();
      setProjectFiles(buildFileTree(data.files));
      addMessage("system", `Project loaded: ${data.files.length} files indexed`);
    } catch (e) {
      addMessage("system", `Error loading project: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const buildFileTree = (files: string[]): FileNode[] => {
    const root: Record<string, FileNode> = {};
    
    for (const file of files.sort()) {
      const parts = file.split("/");
      let current = root;
      
      for (let i = 0; i < parts.length; i++) {
        const part = parts[i];
        const isLast = i === parts.length - 1;
        const path = parts.slice(0, i + 1).join("/");
        
        if (!current[part]) {
          current[part] = {
            name: part,
            path,
            type: isLast ? "file" : "directory",
            children: isLast ? undefined : {},
          };
        }
        if (!isLast) {
          current = current[part].children as Record<string, FileNode>;
        }
      }
    }
    
    return Object.values(root);
  };

  const renderFileTree = (nodes: FileNode[], depth = 0) => (
    <ul style={{ paddingLeft: `${depth * 16}px` }}>
      {nodes.map((node) => (
        <li key={node.path} style={{ listStyle: "none", cursor: "pointer" }}>
          {node.type === "directory" ? (
            <div
              onClick={() => setSelectedFile(node.path)}
              style={{
                color: selectedFile === node.path ? "#3b82f6" : "inherit",
                fontWeight: selectedFile === node.path ? "bold" : "normal",
              }}
            >
              📁 {node.name}
            </div>
          ) : (
            <div
              onClick={() => {
                setSelectedFile(node.path);
                loadFileContent(node.path);
              }}
              style={{
                color: selectedFile === node.path ? "#3b82f6" : "inherit",
                fontWeight: selectedFile === node.path ? "bold" : "normal",
              }}
            >
              📄 {node.name}
            </div>
          )}
          {node.children && Object.keys(node.children).length > 0 && (
            renderFileTree(Object.values(node.children), depth + 1)
          )}
        </li>
      ))}
    </ul>
  );

  const loadFileContent = async (path: string) => {
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/project/files/${path}`);
      if (!res.ok) throw new Error("File not found");
      const data = await res.json();
      setFileContent(data.content);
    } catch (e) {
      setFileContent(`Error loading file: ${e instanceof Error ? e.message : "Unknown error"}`);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMessage = input;
    setInput("");
    addMessage("user", userMessage);
    setIsLoading(true);

    abortControllerRef.current = new AbortController();

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: userMessage,
          provider: selectedProvider || undefined,
          stream: true,
        }),
        signal: abortControllerRef.current.signal,
      });

      if (!res.ok) throw new Error("Chat request failed");

      let assistantContent = "";
      const reader = res.body?.getReader();
      const decoder = new TextDecoder();

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const chunk = decoder.decode(value);
          const lines = chunk.split("\n");
          
          for (const line of lines) {
            if (line.startsWith("data: ")) {
              const data = line.slice(6);
              if (data === "[DONE]") continue;
              if (data.startsWith("ERROR:")) {
                throw new Error(data.slice(6));
              }
              assistantContent += data;
              setMessages((prev) => {
                const last = prev[prev.length - 1];
                if (last && last.role === "assistant") {
                  return [...prev.slice(0, -1), { ...last, content: assistantContent }];
                }
                return [...prev, { role: "assistant" as const, content: assistantContent }];
              });
            }
          }
        }
      }
    } catch (e) {
      if (e instanceof Error && e.name !== "AbortError") {
        addMessage("system", `Error: ${e.message}`);
      }
    } finally {
      setIsLoading(false);
      abortControllerRef.current = null;
    }
  };

  const stopGeneration = () => {
    abortControllerRef.current?.abort();
    setIsLoading(false);
  };

  return (
    <div className="flex h-screen bg-gray-50 dark:bg-gray-900">
      {/* Sidebar */}
      {showSidebar && (
        <aside className="w-80 border-r border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 flex flex-col">
          <div className="p-4 border-b border-gray-200 dark:border-gray-700">
            <h2 className="text-lg font-semibold">Project</h2>
            <div className="mt-2 flex gap-2">
              <input
                type="text"
                value={projectPath}
                onChange={(e) => setProjectPath(e.target.value)}
                placeholder="/path/to/project"
                className="flex-1 px-2 py-1 border rounded text-sm dark:bg-gray-700 dark:border-gray-600"
              />
              <button
                onClick={loadProject}
                disabled={isLoading}
                className="px-3 py-1 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:opacity-50"
              >
                Load
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-auto p-2">
            {renderFileTree(projectFiles)}
          </div>

          <div className="p-4 border-t border-gray-200 dark:border-gray-700">
            <h3 className="text-sm font-medium mb-2">Provider</h3>
            <select
              value={selectedProvider}
              onChange={(e) => setSelectedProvider(e.target.value)}
              className="w-full px-2 py-1 border rounded text-sm dark:bg-gray-700 dark:border-gray-600"
            >
              {providers.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
        </aside>
      )}

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <header className="p-4 border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 flex items-center justify-between">
          <h1 className="text-xl font-bold">DevMind AI</h1>
          <button
            onClick={() => setShowSidebar(!showSidebar)}
            className="p-2 rounded hover:bg-gray-100 dark:hover:bg-gray-700"
          >
            {showSidebar ? "◀" : "▶"}
          </button>
        </header>

        {/* File Content Preview */}
        {selectedFile && (
          <div className="border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800 p-3 max-h-64 overflow-auto">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium">{selectedFile}</span>
            </div>
            <pre className="text-xs overflow-auto whitespace-pre-wrap font-mono">
              {fileContent}
            </pre>
          </div>
        )}

        {/* Messages */}
        <main className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-3xl px-4 py-2 rounded-lg ${
                  msg.role === "user"
                    ? "bg-blue-600 text-white rounded-br-none"
                    : msg.role === "system"
                    ? "bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 text-sm italic"
                    : "bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-bl-none"
                }`}
              >
                {msg.role === "assistant" && (
                  <div className="text-xs text-gray-400 mb-1">DevMind AI</div>
                )}
                <div className="whitespace-pre-wrap">{msg.content}</div>
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </main>

        {/* Input Area */}
        <form onSubmit={handleSubmit} className="p-4 border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
          <div className="flex gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask DevMind anything about your project..."
              className="flex-1 px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
              rows={3}
              disabled={isLoading}
            />
            <div className="flex flex-col justify-between">
              <button
                type="submit"
                disabled={!input.trim() || isLoading}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
              >
                Send
              </button>
              {isLoading && (
                <button
                  type="button"
                  onClick={stopGeneration}
                  className="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 mt-2"
                >
                  Stop
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}