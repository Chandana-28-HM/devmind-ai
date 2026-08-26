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

type AgentMode = "chat" | "debug" | "review" | "test" | "sql" | "research" | "project" | "github" | "devops" | "security" | "docs" | "workflow";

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

interface SQLResult {
  sql: string;
  explanation: string;
  columns: string[];
  rows: any[];
  row_count: number;
  execution_time_ms: number;
  error: string | null;
}

interface ResearchResult {
  query: string;
  summary: string;
  sources: Array<{ title: string; url: string; snippet: string; source: string }>;
  key_points: string[];
  recommendation: string | null;
  timestamp: string;
}

interface ProjectPlanResult {
  name: string;
  description: string;
  estimated_total_hours: number;
  epics: any[];
}

interface TaskProgressResult {
  project: string;
  progress: number;
  total_tasks: number;
  completed: number;
  in_progress: number;
  todo: number;
  blocked: number;
  by_type: Record<string, number>;
  by_priority: Record<string, number>;
  estimated_hours: number;
  epics: any[];
}

interface GitHubPRResult {
  pr_number: number;
  repo: string;
  summary: string;
  issues: any[];
  suggestions: string[];
  risk_level: string;
  files_reviewed: number;
  lines_changed: number;
}

interface GitHubIssueResult {
  issue_number: number;
  repo: string;
  title: string;
  labels: string[];
  priority: string;
  category: string;
  suggested_assignee: string | null;
  estimated_effort: string;
  similar_issues: number[];
}

interface DevOpsOutput {
  dockerfile: string;
  docker_compose: string;
  github_actions: string;
  gitlab_ci: string;
  env_template: string;
  kubernetes: Record<string, string>;
  readme: string;
}

interface SecurityReport {
  summary: Record<string, number>;
  vulnerabilities: any[];
  sast_findings: any[];
  secrets: any[];
}

interface DocsResult {
  content: string;
  format: string;
}

interface WorkflowStepResult {
  id: string;
  name: string;
  status: string;
  result: any;
  error: string | null;
}

interface WorkflowResult {
  id: string;
  status: string;
  steps: WorkflowStepResult[];
}

interface WorkflowTemplate {
  name: string;
  description: string;
  steps: any[];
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
  const [sqlQuestion, setSqlQuestion] = useState("");
  const [researchQuery, setResearchQuery] = useState("");
  const [researchDepth, setResearchDepth] = useState("standard");
  const [projectName, setProjectName] = useState("");
  const [projectDesc, setProjectDesc] = useState("");
  const [githubRepo, setGithubRepo] = useState("");
  const [githubPR, setGithubPR] = useState("");
  const [githubIssue, setGithubIssue] = useState("");
  const [githubToken, setGithubToken] = useState("");
  const [devopsUseAI, setDevOpsUseAI] = useState(true);
  const [securityFile, setSecurityFile] = useState("");
  const [docsFormat, setDocsFormat] = useState("markdown");
  const [docsEnhance, setDocsEnhance] = useState(false);
  const [workflowTemplate, setWorkflowTemplate] = useState("");
  const [workflowId, setWorkflowId] = useState("");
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

  const handleSqlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sqlQuestion.trim() || isLoading) return;

    const question = sqlQuestion;
    addMessage("user", `[SQL Agent] ${question}`);
    setSqlQuestion("");
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/sql/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question,
          use_ai: true,
        }),
      });

      if (!res.ok) throw new Error("SQL query failed");

      const data: SQLResult = await res.json();
      let response = `**SQL Query Result**\n`;
      response += `**Question:** ${question}\n\n`;
      response += `**Generated SQL:**\n\`\`\`sql\n${data.sql}\n\`\`\`\n\n`;
      response += `**Explanation:** ${data.explanation}\n\n`;
      if (data.error) {
        response += `**Error:** ${data.error}\n`;
      } else {
        response += `**Results:** ${data.row_count} rows (${data.execution_time_ms.toFixed(0)}ms)\n`;
        if (data.columns.length > 0) {
          response += `**Columns:** ${data.columns.join(", ")}\n\n`;
          response += `| ${data.columns.join(" | ")} |\n`;
          response += `| ${data.columns.map(() => "---").join(" | ")} |\n`;
          data.rows.slice(0, 20).forEach((row: any) => {
            response += `| ${data.columns.map((c: string) => row[c] ?? "").join(" | ")} |\n`;
          });
          if (data.rows.length > 20) {
            response += `\n... and ${data.rows.length - 20} more rows\n`;
          }
        }
      }
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleResearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!researchQuery.trim() || isLoading) return;

    const query = researchQuery;
    addMessage("user", `[Research Agent] ${query}`);
    setResearchQuery("");
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/research`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: query,
          max_sources: 5,
          depth: researchDepth,
        }),
      });

      if (!res.ok) throw new Error("Research failed");

      const data: ResearchResult = await res.json();
      let response = `**Research Results**\n`;
      response += `**Query:** ${data.query}\n\n`;
      response += `**Summary:** ${data.summary}\n\n`;
      if (data.key_points.length > 0) {
        response += `**Key Points:**\n`;
        data.key_points.forEach((point: string) => {
          response += `- ${point}\n`;
        });
        response += "\n";
      }
      if (data.recommendation) {
        response += `**Recommendation:** ${data.recommendation}\n\n`;
      }
      if (data.sources.length > 0) {
        response += `**Sources:**\n`;
        data.sources.forEach((src: any) => {
          response += `- [${src.title}](${src.url}) - ${src.snippet.substring(0, 100)}...\n`;
        });
      }
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleProjectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectName.trim() || !projectDesc.trim() || isLoading) return;

    const name = projectName;
    const desc = projectDesc;
    addMessage("user", `[Project Manager] Create plan: ${name}`);
    setProjectName("");
    setProjectDesc("");
    setIsLoading(true);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/project/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name,
          description: desc,
          use_ai: true,
        }),
      });

      if (!res.ok) throw new Error("Project plan creation failed");

      const data: ProjectPlanResult = await res.json();
      let response = `**Project Plan: ${data.name}**\n`;
      response += `**Description:** ${data.description}\n`;
      response += `**Estimated Total Hours:** ${data.estimated_total_hours}\n\n`;
      data.epics.forEach((epic: any) => {
        response += `## Epic: ${epic.title}\n`;
        if (epic.description) response += `${epic.description}\n\n`;
        epic.tasks.forEach((task: any) => {
          response += `- [${task.priority.toUpperCase()}] ${task.title} (${task.type}) - ${task.estimated_hours || 0}h\n`;
          task.subtasks.forEach((sub: any) => {
            response += `  - ${sub.title} (${sub.estimated_hours || 0}h)\n`;
          });
        });
        response += "\n";
      });
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleGithubSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    setIsLoading(true);

    try {
      if (githubToken.trim()) {
        await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/github/token`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: githubToken }),
        });
        setGithubToken("");
        addMessage("system", "GitHub token saved");
      } else if (githubRepo.trim() && githubPR.trim()) {
        const repo = githubRepo;
        const pr = parseInt(githubPR);
        addMessage("user", `[GitHub Agent] Analyze PR #${pr} in ${repo}`);
        setGithubPR("");

        const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/github/pr/analyze`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ repo, pr_number: pr }),
        });

        if (!res.ok) throw new Error("PR analysis failed");

        const data: GitHubPRResult = await res.json();
        let response = `**PR Analysis: #${data.pr_number} in ${data.repo}**\n`;
        response += `**Risk Level:** ${data.risk_level.toUpperCase()}\n`;
        response += `**Files Reviewed:** ${data.files_reviewed} | **Lines Changed:** ${data.lines_changed}\n\n`;
        response += `**Summary:** ${data.summary}\n\n`;
        if (data.issues.length > 0) {
          response += `**Issues Found:**\n`;
          data.issues.slice(0, 10).forEach((issue: any) => {
            response += `- [${issue.severity.toUpperCase()}] ${issue.file}:${issue.line} - ${issue.message}\n  Fix: ${issue.suggestion}\n`;
          });
        }
        if (data.suggestions.length > 0) {
          response += `\n**Suggestions:**\n`;
          data.suggestions.forEach((s: string) => response += `- ${s}\n`);
        }
        addMessage("assistant", response);
      } else if (githubRepo.trim() && githubIssue.trim()) {
        const repo = githubRepo;
        const issue = parseInt(githubIssue);
        addMessage("user", `[GitHub Agent] Triage issue #${issue} in ${repo}`);
        setGithubIssue("");

        const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/github/issue/triage`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ repo, issue_number: issue }),
        });

        if (!res.ok) throw new Error("Issue triage failed");

        const data: GitHubIssueResult = await res.json();
        let response = `**Issue Triage: #${data.issue_number} in ${data.repo}**\n`;
        response += `**Title:** ${data.title}\n`;
        response += `**Priority:** ${data.priority.toUpperCase()} | **Category:** ${data.category} | **Effort:** ${data.estimated_effort}\n`;
        if (data.suggested_assignee) response += `**Suggested Assignee:** ${data.suggested_assignee}\n`;
        if (data.labels.length > 0) response += `**Labels:** ${data.labels.join(", ")}\n`;
        addMessage("assistant", response);
      } else {
        addMessage("system", "Enter GitHub token, or repo + PR number, or repo + issue number");
      }
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleDevOpsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    setIsLoading(true);
    addMessage("user", `[DevOps Agent] Generate DevOps configuration (AI: ${devopsUseAI})`);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/devops/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ use_ai: devopsUseAI }),
      });

      if (!res.ok) throw new Error("DevOps generation failed");

      const data: DevOpsOutput = await res.json();
      let response = `**DevOps Configuration Generated**\n\n`;
      response += `**Dockerfile:**\n\`\`\`dockerfile\n${data.dockerfile.substring(0, 500)}...\n\`\`\`\n\n`;
      response += `**Docker Compose:**\n\`\`\`yaml\n${data.docker_compose.substring(0, 500)}...\n\`\`\`\n\n`;
      response += `**GitHub Actions:**\n\`\`\`yaml\n${data.github_actions.substring(0, 500)}...\n\`\`\`\n\n`;
      response += `**GitLab CI:**\n\`\`\`yaml\n${data.gitlab_ci.substring(0, 500)}...\n\`\`\`\n\n`;
      response += `**.env.example:**\n\`\`\`\n${data.env_template}\n\`\`\`\n\n`;
      response += `**Kubernetes:** ${Object.keys(data.kubernetes).length} manifests\n`;
      response += `**README:** ${data.readme.substring(0, 200)}...\n`;
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSecuritySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    setIsLoading(true);
    const targetFile = securityFile || "full project";
    addMessage("user", `[Security Agent] Scan ${targetFile}`);
    setSecurityFile("");

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/security/scan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      if (!res.ok) throw new Error("Security scan failed");

      const data: SecurityReport = await res.json();
      let response = `**Security Scan Results**\n\n`;
      response += `**Summary:** ${JSON.stringify(data.summary)}\n\n`;
      
      if (data.vulnerabilities.length > 0) {
        response += `**Vulnerabilities (${data.vulnerabilities.length}):**\n`;
        data.vulnerabilities.slice(0, 5).forEach((v: any) => {
          response += `- [${v.severity.toUpperCase()}] ${v.package}@${v.version} - ${v.title}\n`;
        });
        response += "\n";
      }
      
      if (data.sast_findings.length > 0) {
        response += `**SAST Findings (${data.sast_findings.length}):**\n`;
        data.sast_findings.slice(0, 5).forEach((f: any) => {
          response += `- [${f.severity.toUpperCase()}] ${f.file}:${f.line} - ${f.message}\n`;
        });
        response += "\n";
      }
      
      if (data.secrets.length > 0) {
        response += `**Secrets Found (${data.secrets.length}):**\n`;
        data.secrets.slice(0, 5).forEach((s: any) => {
          response += `- ${s.type} in ${s.file}:${s.line}\n`;
        });
      }
      
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleDocsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    setIsLoading(true);
    addMessage("user", `[Docs Agent] Generate documentation (${docsFormat}, enhance: ${docsEnhance})`);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/docs/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format: docsFormat, enhance: docsEnhance }),
      });

      if (!res.ok) throw new Error("Documentation generation failed");

      const data: DocsResult = await res.json();
      let response = `**Documentation Generated** (${data.format})\n\n`;
      response += data.content.substring(0, 3000);
      if (data.content.length > 3000) response += "\n... (truncated)";
      addMessage("assistant", response);
    } catch (e) {
      addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleWorkflowSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLoading) return;

    setIsLoading(true);

    if (workflowTemplate.trim()) {
      addMessage("user", `[Workflow Agent] Create workflow from template: ${workflowTemplate}`);
      setWorkflowTemplate("");

      try {
        const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/workflow/template/${workflowTemplate}`, {
          method: "POST",
        });

        if (!res.ok) throw new Error("Workflow creation failed");

        const data = await res.json();
        addMessage("assistant", `**Workflow Created**\nID: ${data.id}\nName: ${data.name}\nSteps: ${data.steps}`);
        setWorkflowId(data.id);
      } catch (e) {
        addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
      }
    } else if (workflowId.trim()) {
      addMessage("user", `[Workflow Agent] Execute workflow: ${workflowId}`);

      try {
        const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/workflow/execute`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ workflow_id: workflowId }),
        });

        if (!res.ok) throw new Error("Workflow execution failed");

        const data: WorkflowResult = await res.json();
        let response = `**Workflow Executed**\nStatus: ${data.status}\n\n`;
        data.steps.forEach((step: any) => {
          const icon = step.status === "completed" ? "✅" : step.status === "failed" ? "❌" : "⏳";
          response += `${icon} ${step.name}: ${step.status}\n`;
          if (step.error) response += `  Error: ${step.error}\n`;
        });
        addMessage("assistant", response);
        setWorkflowId("");
      } catch (e) {
        addMessage("system", `Error: ${e instanceof Error ? e.message : "Unknown error"}`);
      }
    } else {
      addMessage("system", "Enter a template name or workflow ID");
    }

    setIsLoading(false);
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
      case "sql":
        handleSqlSubmit(e);
        break;
      case "research":
        handleResearchSubmit(e);
        break;
      case "project":
        handleProjectSubmit(e);
        break;
      case "github":
        handleGithubSubmit(e);
        break;
      case "devops":
        handleDevOpsSubmit(e);
        break;
      case "security":
        handleSecuritySubmit(e);
        break;
      case "docs":
        handleDocsSubmit(e);
        break;
      case "workflow":
        handleWorkflowSubmit(e);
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
    sql: "🗄️ SQL",
    research: "🔬 Research",
    project: "📋 Project",
    github: "🐙 GitHub",
    devops: "🚀 DevOps",
    security: "🔒 Security",
    docs: "📚 Docs",
    workflow: "🔄 Workflow",
  };

  const agentPlaceholders: Record<AgentMode, string> = {
    chat: "Ask DevMind anything about your project...",
    debug: "Paste error message here...",
    review: "Enter file path to review (or leave empty for full project)...",
    test: "Enter file path to generate tests for...",
    sql: "Ask a question about your data (e.g., 'Show top 10 users by orders')...",
    research: "Research a topic (e.g., 'Compare Next.js vs Nuxt for SaaS')...",
    project: "Enter project name and description to create a plan...",
    github: "Enter GitHub token, or repo + PR/issue number...",
    devops: "Generate Dockerfile, docker-compose, CI/CD, K8s manifests...",
    security: "Scan for vulnerabilities, secrets, SAST issues...",
    docs: "Generate documentation from code...",
    workflow: "Create and execute multi-agent workflows...",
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
            {(["chat", "debug", "review", "test", "sql", "research", "project", "github", "devops", "security", "docs", "workflow"] as AgentMode[]).map((mode) => (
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

          {agentMode === "sql" && (
            <div className="space-y-2">
              <textarea
                value={sqlQuestion}
                onChange={(e) => setSqlQuestion(e.target.value)}
                placeholder={agentPlaceholders.sql}
                className="w-full px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
                rows={3}
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!sqlQuestion.trim() || isLoading}
                  className="px-6 py-2 bg-teal-600 text-white rounded-lg hover:bg-teal-700 disabled:opacity-50"
                >
                  Query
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

          {agentMode === "research" && (
            <div className="space-y-2">
              <textarea
                value={researchQuery}
                onChange={(e) => setResearchQuery(e.target.value)}
                placeholder={agentPlaceholders.research}
                className="w-full px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
                rows={3}
                disabled={isLoading}
              />
              <select
                value={researchDepth}
                onChange={(e) => setResearchDepth(e.target.value)}
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              >
                <option value="quick">Quick (2-3 sentences)</option>
                <option value="standard">Standard (comprehensive)</option>
                <option value="deep">Deep (detailed analysis)</option>
              </select>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!researchQuery.trim() || isLoading}
                  className="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                >
                  Research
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

          {agentMode === "project" && (
            <div className="space-y-2">
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Project name (e.g., E-commerce Platform)"
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <textarea
                value={projectDesc}
                onChange={(e) => setProjectDesc(e.target.value)}
                placeholder="Project description (e.g., Build an e-commerce site with cart, payments, admin)..."
                className="w-full px-4 py-2 border rounded-lg resize-none dark:bg-gray-700 dark:border-gray-600"
                rows={2}
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!projectName.trim() || !projectDesc.trim() || isLoading}
                  className="px-6 py-2 bg-pink-600 text-white rounded-lg hover:bg-pink-700 disabled:opacity-50"
                >
                  Create Plan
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

          {agentMode === "github" && (
            <div className="space-y-2">
              <input
                type="password"
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
                placeholder="GitHub Personal Access Token (optional, saves for session)"
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={githubRepo}
                  onChange={(e) => setGithubRepo(e.target.value)}
                  placeholder="Repo (owner/repo)"
                  className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                  disabled={isLoading}
                />
                <input
                  type="text"
                  value={githubPR}
                  onChange={(e) => setGithubPR(e.target.value)}
                  placeholder="PR Number"
                  className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                  disabled={isLoading}
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={githubIssue}
                  onChange={(e) => setGithubIssue(e.target.value)}
                  placeholder="Issue Number"
                  className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                  disabled={isLoading}
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-gray-800 text-white rounded-lg hover:bg-gray-700 disabled:opacity-50"
                >
                  {githubToken ? "Save Token" : githubPR ? "Analyze PR" : "Triage Issue"}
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

          {agentMode === "devops" && (
            <div className="space-y-2">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={devopsUseAI}
                  onChange={(e) => setDevOpsUseAI(e.target.checked)}
                  className="w-4 h-4"
                  disabled={isLoading}
                />
                <span className="text-sm">Use AI for generation (vs templates)</span>
              </label>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-teal-600 text-white rounded-lg hover:bg-teal-700 disabled:opacity-50"
                >
                  Generate DevOps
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

          {agentMode === "security" && (
            <div className="space-y-2">
              <input
                type="text"
                value={securityFile}
                onChange={(e) => setSecurityFile(e.target.value)}
                placeholder="File to scan (optional, leave empty for full project)"
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
                >
                  Scan Security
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

          {agentMode === "docs" && (
            <div className="space-y-2">
              <select
                value={docsFormat}
                onChange={(e) => setDocsFormat(e.target.value)}
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              >
                <option value="markdown">Markdown</option>
                <option value="html">HTML</option>
                <option value="json">JSON</option>
              </select>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={docsEnhance}
                  onChange={(e) => setDocsEnhance(e.target.checked)}
                  className="w-4 h-4"
                  disabled={isLoading}
                />
                <span className="text-sm">Enhance with AI</span>
              </label>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                >
                  Generate Docs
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

          {agentMode === "workflow" && (
            <div className="space-y-2">
              <input
                type="text"
                value={workflowTemplate}
                onChange={(e) => setWorkflowTemplate(e.target.value)}
                placeholder="Template: code_review_pipeline, feature_development, bug_fix_workflow, project_setup_workflow, database_migration_workflow, refactoring_workflow"
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <input
                type="text"
                value={workflowId}
                onChange={(e) => setWorkflowId(e.target.value)}
                placeholder="Or enter Workflow ID to execute"
                className="w-full px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600"
                disabled={isLoading}
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="px-6 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
                >
                  {workflowTemplate ? "Create from Template" : "Execute Workflow"}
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