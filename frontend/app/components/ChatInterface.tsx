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
  children?: Record<string, FileNode>;
}

type AgentMode = "chat" | "debug" | "review" | "test";

interface DebugResult {
  likely_file: string | null;
  problem: string;
  suggested_fix: string;
  confidence: number;
  context_lines: string[] | null;
}

interface ReviewResult {
  total_files?: number;
  total_issues?: number;
  by_severity?: Record<string, number>;
  by_category?: Record<string, number>;
  issues?: any[];
  file?: string;
}

interface TestResult {
  tests: Array<{ name: string; code: string; type: string }>;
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
  const [agentMode, setAgentMode] = useState<AgentMode>("chat");
  const [debugError, setDebugError] = useState("");
  const [debugStackTrace, setDebugStackTrace] = useState("");
  const [reviewFile, setReviewFile] = useState("");
  const [testFile, setTestFile] = useState("");
  const [testType, setTestType] = useState("unit");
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
      let current: Record<string, FileNode> = root;
      
      for (let i = 0; i < parts.length; i++) {
        const part = parts[i];
        const isLast = i === parts.length - 1;
        const path = parts.slice(0, i + 1).join("/");
        
        if (!current[part]) {
          current[part] = {
            name: part,
            path,
            type: isLast ? "file" : "directory",
            children: isLast ? undefined : {} as Record<string, FileNode>,
          };
        }
        if (!isLast && current[part].children) {
          current = current[part].children as Record<string, FileNode>;
        }
      }
    }
    
    return Object.values(root);
  };

  const renderFileTree = (nodes: FileNode[], depth = 0) => {
    return (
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
  };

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

  const handleChatSubmit = async (e: React.FormEvent) => {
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

  const handleDebugSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!debugError.trim() || isLoading) return;

    const errorMsg = debugError;
    const stackTrace = debugStackTrace;
    addMessage("user", `[Debug] Error: ${errorMsg}${stackTrace ? `\nStack: ${stackTrace}` : ""}`);
    setDebugError("");
    setDebugStackTrace("");
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/debug`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          error: errorMsg,
          stack_trace: stackTrace || undefined,
          use_ai: true,
        }),
      });

      if (!res.ok) throw new Error("Debug request failed");

      const data: DebugResult = await res.json();
      let response = `**Debug Analysis**\n`;
      response += `**Likely File:** ${data.likely_file || "Unknown"}\n`;
      response += `**Problem:** ${data.problem}\n`;
      response += `**Confidence:** ${data.confidence}%\n\n`;
      response += `**Suggested Fix:**\n${data.suggested_fix}\n`;
      if (data.context_lines) {
        response += `\n**Context:**\n\`\`\`\n${data.context_lines.join("\n")}\n\`\`\``;
      }
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    addMessage("user", `[Code Review] ${reviewFile ? `File: ${reviewFile}` : "Full project"}`);
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          file_path: reviewFile || undefined,
          use_ai: false,
        }),
      });

      if (!res.ok) throw new Error("Review request failed");

      const data: ReviewResult = await res.json();
      let response = `**Code Review Results**\n`;
      
      if (data.total_files !== undefined) {
        response += `**Files:** ${data.total_files} | **Issues:** ${data.total_issues}\n`;
        response += `**By Severity:** ${JSON.stringify(data.by_severity)}\n`;
        response += `**By Category:** ${JSON.stringify(data.by_category)}\n\n`;
        if (data.issues && data.issues.length > 0) {
          response += `**Top Issues:**\n`;
          data.issues.slice(0, 10).forEach((issue: any) => {
            response += `- [${issue.severity.toUpperCase()}] ${issue.file}:${issue.line} - ${issue.message}\n`;
          });
        }
      } else if (data.file) {
        response += `**File:** ${data.file}\n`;
        if (data.issues && data.issues.length > 0) {
          data.issues.forEach((issue: any) => {
            response += `- [${issue.severity.toUpperCase()}] Line ${issue.line}: ${issue.message}\n  Fix: ${issue.suggestion}\n`;
          });
        } else {
          response += "No issues found.\n";
        }
      }
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleTestSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!testFile.trim() || isLoading) return;

    const file = testFile;
    addMessage("user", `[Test Generator] File: ${file} | Type: ${testType}`);
    setTestFile("");
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/test/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          file_path: file,
          test_type: testType,
          use_ai: true,
        }),
      });

      if (!res.ok) throw new Error("Test generation failed");

      const data: TestResult = await res.json();
      let response = `**Generated Tests**\n`;
      data.tests.forEach((test) => {
        response += `\n**File:** ${test.name} (${test.type})\n`;
        response += `\`\`\`\n${test.code}\n\`\`\`\n`;
      });
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    switch (agentMode) {
      case "chat":
        handleChatSubmit(e);
        break;
      case "debug":
        handleDebugSubmit(e);
        break;
      case "review":
        handleReviewSubmit(e);
        break;
      case "test":
        handleTestSubmit(e);
        break;
    }
  };

  const stopGeneration = () => {
    abortControllerRef.current?.abort();
    setIsLoading(false);
  };

  const agentLabels: Record<AgentMode, string> = {
    chat: "💬 Chat",
    debug: "🐛 Debug",
    review: "🔍 Review",
    test: "🧪 Test",
  };

  const agentPlaceholders: Record<AgentMode, string> = {
    chat: "Ask DevMind anything about your project...",
    debug: "Paste error message here...",
    review: "Enter file path to review (or leave empty for full project)...",
    test: "Enter file path to generate tests for...",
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

        {/* Agent Mode Selector */}
        <div className="border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-3">
          <div className="flex gap-2 overflow-x-auto pb-2">
            {(["chat", "debug", "review", "test"] as AgentMode[]).map((mode) => (
              <button
                key={mode}
                onClick={() => setAgentMode(mode)}
                className={`px-4 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
                  agentMode === mode
                    ? "bg-blue-600 text-white"
                    : "bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-600"
                }`}
              >
                {agentLabels[mode]}
              </button>
            ))}
          </div>
        </div>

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

        {/* Agent-Specific Input Forms */}
        <form onSubmit={handleSubmit} className="p-4 border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
          {agentMode === "chat" && (
            <div className="flex gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={agentPlaceholders.chat}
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
          )}

          {agentMode === "debug" && (
            <div className="space-y-2">
              <textarea
                value={debugError}
                onChange={(e) => setDebugError(e.target.value)}
                placeholder={agentPlaceholders.debug}
                className="w-full px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
                rows={3}
                disabled={isLoading}
              />
              <textarea
                value={debugStackTrace}
                onChange={(e) => setDebugStackTrace(e.target.value)}
                placeholder="Stack trace (optional)..."
                className="w-full px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
                rows={2}
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!debugError.trim() || isLoading}
                  className="px-6 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-700 disabled:opacity-50"
                >
                  Analyze
                </button>
                {isLoading && (
                  <button
                    type="button"
                    onClick={stopGeneration}
                    className="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700"
                  >
                    Stop
                  </button>
                )}
              </div>
            </div>
          )}

          {agentMode === "review" && (
            <div className="space-y-2">
              <input
                type="text"
                value={reviewFile}
                onChange={(e) => setReviewFile(e.target.value)}
                placeholder={agentPlaceholders.review}
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
                >
                  Review
                </button>
                {isLoading && (
                  <button
                    type="button"
                    onClick={stopGeneration}
                    className="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700"
                  >
                    Stop
                  </button>
                )}
              </div>
            </div>
          )}

          {agentMode === "test" && (
            <div className="space-y-2">
              <input
                type="text"
                value={testFile}
                onChange={(e) => setTestFile(e.target.value)}
                placeholder={agentPlaceholders.test}
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <select
                value={testType}
                onChange={(e) => setTestType(e.target.value)}
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              >
                <option value="unit">Unit Tests</option>
                <option value="integration">Integration Tests</option>
                <option value="edge">Edge Cases</option>
              </select>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!testFile.trim() || isLoading}
                  className="px-6 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50"
                >
                  Generate Tests
                </button>
                {isLoading && (
                  <button
                    type="button"
                    onClick={stopGeneration}
                    className="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700"
                  >
                    Stop
                  </button>
                )}
              </div>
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
                    <div className="text-xs text-gray-400 mb-1">
                      DevMind AI {agentMode !== "chat" && `(${agentLabels[agentMode]})`}
                    </div>
                  )}
                  <div className="whitespace-pre-wrap">{msg.content}</div>
                </div>
              </div>
            ))}
            <div ref={messagesEndRef} />
          </main>
        </form>
      </div>
    </div>
  );
}