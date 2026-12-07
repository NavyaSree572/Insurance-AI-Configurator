import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  FileCheck2,
  FileText,
  History,
  LayoutDashboard,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
  XCircle,
} from 'lucide-react';
import type {
  AuditLogItem,
  ConfigurationDetail,
  ConfigurationSummary,
  DashboardMetrics,
  DocumentItem,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

type ActiveTab =
  | 'dashboard'
  | 'documents'
  | 'workspace'
  | 'validation'
  | 'approvals'
  | 'explorer'
  | 'traces';

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('dashboard');
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [configs, setConfigs] = useState<ConfigurationSummary[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<ConfigurationDetail | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);

  // Upload & workflow execution states
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [providerMode, setProviderMode] = useState<'gemini' | 'mock'>('gemini');
  const [isUploading, setIsUploading] = useState(false);
  const [statusBanner, setStatusBanner] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Human Approval form states
  const [reviewerName, setReviewerName] = useState('Senior Underwriter');
  const [reviewNotes, setReviewNotes] = useState('');
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);

  const loadAllData = async () => {
    try {
      const [dashRes, docsRes, cfgRes, auditRes] = await Promise.all([
        fetch(`${API_BASE}/api/dashboard`),
        fetch(`${API_BASE}/api/documents`),
        fetch(`${API_BASE}/api/configurations`),
        fetch(`${API_BASE}/api/audit-logs`),
      ]);
      if (dashRes.ok) setMetrics(await dashRes.json());
      if (docsRes.ok) setDocuments(await docsRes.json());
      if (cfgRes.ok) {
        const cfgList: ConfigurationSummary[] = await cfgRes.json();
        setConfigs(cfgList);
        if (cfgList.length > 0 && !selectedThreadId) {
          setSelectedThreadId(cfgList[0].thread_id);
        }
      }
      if (auditRes.ok) setAuditLogs(await auditRes.json());
    } catch {
      setStatusBanner({
        type: 'error',
        text: 'Cannot reach FastAPI backend at http://127.0.0.1:8000. Ensure Uvicorn is running.',
      });
    }
  };

  const loadConfigurationDetail = async (threadId: string) => {
    try {
      const res = await fetch(`${API_BASE}/api/configurations/${threadId}`);
      if (res.ok) {
        setSelectedDetail(await res.json());
      }
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadAllData();
  }, []);

  useEffect(() => {
    if (selectedThreadId) {
      loadConfigurationDetail(selectedThreadId);
    }
  }, [selectedThreadId]);

  const handleStartWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;

    setIsUploading(true);
    setStatusBanner(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);

      const res = await fetch(`${API_BASE}/api/workflows/start?provider=${providerMode}`, {
        method: 'POST',
        body: formData,
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Workflow execution failed');
      }

      setSelectedThreadId(data.thread_id);
      await loadAllData();
      await loadConfigurationDetail(data.thread_id);

      setStatusBanner({
        type: 'success',
        text: data.requires_human_approval
          ? `Workflow ${data.thread_id} paused at Human Approval Gate (${data.approval_reasons.join('; ')}).`
          : `Workflow ${data.thread_id} completed and auto-approved!`,
      });
      setActiveTab(data.requires_human_approval ? 'approvals' : 'workspace');
    } catch (err) {
      setStatusBanner({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unexpected error uploading PDF.',
      });
    } finally {
      setIsUploading(false);
    }
  };

  const handleHumanDecision = async (action: 'approve' | 'reject') => {
    if (!selectedThreadId) return;
    setIsSubmittingReview(true);
    setStatusBanner(null);

    try {
      const res = await fetch(`${API_BASE}/api/workflows/${selectedThreadId}/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action,
          reviewer: reviewerName,
          notes: reviewNotes || (action === 'approve' ? 'Approved after underwriter verification.' : 'Rejected during review.'),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to submit review decision');

      await loadAllData();
      await loadConfigurationDetail(selectedThreadId);
      setReviewNotes('');
      setStatusBanner({
        type: 'success',
        text: `Workflow ${selectedThreadId} marked as ${data.approval_status.toUpperCase()} (v${data.version}).`,
      });
    } catch (err) {
      setStatusBanner({
        type: 'error',
        text: err instanceof Error ? err.message : 'Error resolving approval.',
      });
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const navItems: { id: ActiveTab; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'documents', label: 'Document Upload', icon: <Upload className="w-4 h-4" /> },
    { id: 'workspace', label: 'AI Config Workspace', icon: <Sparkles className="w-4 h-4" /> },
    { id: 'validation', label: 'Validation Center', icon: <ShieldCheck className="w-4 h-4" /> },
    {
      id: 'approvals',
      label: 'Human Approvals',
      icon: <FileCheck2 className="w-4 h-4" />,
      badge: metrics?.pending_approvals || undefined,
    },
    { id: 'explorer', label: 'Explorer & Audit', icon: <History className="w-4 h-4" /> },
    { id: 'traces', label: 'Agent Monitor', icon: <Activity className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Left Enterprise Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col shrink-0">
        <div className="p-5 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center font-bold text-white">
              AI
            </div>
            <div>
              <h1 className="font-semibold text-sm tracking-wide">PolicyForge AI</h1>
              <p className="text-xs text-slate-400">Insurance Configurator</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                activeTab === item.id
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <span className="flex items-center gap-2.5">
                {item.icon}
                {item.label}
              </span>
              {item.badge !== undefined && item.badge > 0 && (
                <span className="px-2 py-0.5 text-xs rounded-full bg-amber-500 text-slate-950 font-semibold">
                  {item.badge}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs text-slate-400 space-y-1">
          <div>Engine: LangGraph + Gemini</div>
          <div>Persistence: SQLite + ChromaDB</div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="h-16 bg-white border-b border-slate-200 px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold text-slate-800 capitalize">
              {navItems.find((n) => n.id === activeTab)?.label}
            </h2>
            {configs.length > 0 && (
              <select
                value={selectedThreadId || ''}
                onChange={(e) => setSelectedThreadId(e.target.value)}
                className="ml-4 text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-slate-50 text-slate-700"
              >
                {configs.map((c) => (
                  <option key={c.thread_id} value={c.thread_id}>
                    {c.product_id} — {c.product_name} ({c.thread_id}) [{c.approval_status}]
                  </option>
                ))}
              </select>
            )}
          </div>

          <button
            onClick={() => {
              loadAllData();
              if (selectedThreadId) loadConfigurationDetail(selectedThreadId);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </header>

        {/* Notification Banner */}
        {statusBanner && (
          <div
            className={`mx-6 mt-4 p-3.5 rounded-lg border text-sm flex items-center justify-between ${
              statusBanner.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-rose-50 border-rose-200 text-rose-800'
            }`}
          >
            <span>{statusBanner.text}</span>
            <button onClick={() => setStatusBanner(null)} className="text-xs underline ml-4">
              Dismiss
            </button>
          </div>
        )}

        <div className="p-6 space-y-6 overflow-y-auto">
          {/* 1. DASHBOARD VIEW */}
          {activeTab === 'dashboard' && (
            <>
              <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
                <KpiCard title="Total Products" value={metrics?.total_products ?? 0} icon={<ShieldCheck className="w-5 h-5 text-indigo-600" />} />
                <KpiCard title="Docs Processed" value={metrics?.documents_processed ?? 0} icon={<FileText className="w-5 h-5 text-sky-600" />} />
                <KpiCard title="Configs Generated" value={metrics?.configurations_generated ?? 0} icon={<Sparkles className="w-5 h-5 text-violet-600" />} />
                <KpiCard title="Pending Approvals" value={metrics?.pending_approvals ?? 0} icon={<Clock className="w-5 h-5 text-amber-600" />} />
                <KpiCard title="Validation Failures" value={metrics?.validation_failures ?? 0} icon={<ShieldAlert className="w-5 h-5 text-rose-600" />} />
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-5">
                <h3 className="font-semibold text-slate-800 mb-4">Recent Workflow & Approval Activity</h3>
                {!metrics?.recent_activity?.length ? (
                  <p className="text-sm text-slate-500">No workflow runs recorded yet. Go to Document Upload to process an insurance PDF.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {metrics.recent_activity.map((item) => (
                      <div key={item.id} className="py-3 flex items-center justify-between text-sm">
                        <div>
                          <span className="font-medium text-slate-800">{item.product_id}</span>{' '}
                          <span className="text-slate-400">({item.thread_id} • v{item.version})</span>
                          <p className="text-slate-600 text-xs mt-0.5">{item.notes}</p>
                        </div>
                        <div className="text-right">
                          <StatusBadge status={item.action} />
                          <div className="text-xs text-slate-400 mt-1">{item.reviewer}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}

          {/* 2. DOCUMENT UPLOAD VIEW */}
          {activeTab === 'documents' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <form onSubmit={handleStartWorkflow} className="bg-white rounded-xl border border-slate-200 p-6 space-y-4">
                <h3 className="font-semibold text-slate-800">Upload Insurance Requirement Specification</h3>
                <p className="text-sm text-slate-500">
                  Upload a PDF specification. The multi-agent LangGraph pipeline will parse pages, index chunks into ChromaDB, extract structured rules, and validate underwriting limits.
                </p>

                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">Select PDF File</label>
                  <input
                    type="file"
                    accept=".pdf"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                    className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100"
                    required
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">LLM Extraction Provider</label>
                  <select
                    value={providerMode}
                    onChange={(e) => setProviderMode(e.target.value as 'gemini' | 'mock')}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  >
                    <option value="gemini">Google Gemini (Live AI Extraction)</option>
                    <option value="mock">Mock Provider (Deterministic Offline Demo)</option>
                  </select>
                </div>

                <button
                  type="submit"
                  disabled={!selectedFile || isUploading}
                  className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 text-white font-medium rounded-lg text-sm transition"
                >
                  {isUploading ? 'Running Multi-Agent Workflow...' : 'Start Autonomous Configuration'}
                </button>
              </form>

              <div className="bg-white rounded-xl border border-slate-200 p-6">
                <h3 className="font-semibold text-slate-800 mb-4">Processed Documents ({documents.length})</h3>
                <div className="space-y-3">
                  {documents.map((doc) => (
                    <div key={doc.id} className="p-3.5 rounded-lg border border-slate-200 flex items-center justify-between">
                      <div>
                        <div className="font-medium text-sm text-slate-800">{doc.filename}</div>
                        <div className="text-xs text-slate-500">
                          {doc.total_pages} page(s) • {doc.chunks_indexed} verified items
                        </div>
                      </div>
                      <StatusBadge status={doc.status} />
                    </div>
                  ))}
                  {documents.length === 0 && (
                    <p className="text-sm text-slate-500">No documents uploaded yet.</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* 3. AI CONFIGURATION WORKSPACE */}
          {activeTab === 'workspace' && selectedDetail && (
            <div className="space-y-6">
              <div className="bg-white rounded-xl border border-slate-200 p-6">
                <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
                      {selectedDetail.policy_configuration.product_type}
                    </span>
                    <h3 className="text-xl font-bold text-slate-900">
                      {selectedDetail.policy_configuration.product_name} ({selectedDetail.product_id})
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Source: {selectedDetail.document_name} • Version {selectedDetail.version}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={selectedDetail.validation_status} />
                    <StatusBadge status={selectedDetail.approval_status} />
                  </div>
                </div>

                <h4 className="font-semibold text-slate-800 mt-5 mb-3">Coverages & Financial Terms</h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm text-left border-collapse">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500 text-xs uppercase">
                        <th className="py-2.5 px-3">Coverage</th>
                        <th className="py-2.5 px-3">Type</th>
                        <th className="py-2.5 px-3">Limit</th>
                        <th className="py-2.5 px-3">Deductible</th>
                        <th className="py-2.5 px-3">Annual Premium</th>
                        <th className="py-2.5 px-3">Source Citation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedDetail.policy_configuration.coverages.map((cov) => (
                        <tr key={cov.coverage_id} className="hover:bg-slate-50">
                          <td className="py-3 px-3 font-medium text-slate-800">
                            {cov.coverage_name}
                            <div className="text-xs text-slate-400">{cov.coverage_id}</div>
                          </td>
                          <td className="py-3 px-3">
                            <span className={`px-2 py-0.5 rounded text-xs font-medium ${cov.mandatory ? 'bg-indigo-50 text-indigo-700' : 'bg-slate-100 text-slate-600'}`}>
                              {cov.mandatory ? 'Mandatory' : 'Optional'}
                            </span>
                          </td>
                          <td className="py-3 px-3 font-mono">${cov.limit?.toLocaleString() ?? 'N/A'}</td>
                          <td className="py-3 px-3 font-mono">${cov.deductible?.toLocaleString() ?? 'N/A'}</td>
                          <td className="py-3 px-3 font-mono">${cov.premium?.toLocaleString() ?? 'N/A'}</td>
                          <td className="py-3 px-3 text-xs text-slate-600 max-w-xs">
                            {cov.source_reference ? (
                              <>
                                <span className="font-semibold text-indigo-600">
                                  p.{cov.source_reference.page}:
                                </span>{' '}
                                "{cov.source_reference.quote}"
                              </>
                            ) : (
                              <span className="text-amber-600">System Proposal</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Rules & Exclusions */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <RuleListCard title="Eligibility Rules" rules={selectedDetail.policy_configuration.eligibility_rules} />
                <RuleListCard title="Standard Exclusions" rules={selectedDetail.policy_configuration.exclusions} />
                <RuleListCard title="Business & State Rules" rules={selectedDetail.policy_configuration.business_rules} />
              </div>
            </div>
          )}

          {/* 4. VALIDATION CENTER */}
          {activeTab === 'validation' && selectedDetail && (
            <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-5">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-slate-800">
                  Underwriting & Traceability Validation Report ({selectedDetail.product_id})
                </h3>
                <StatusBadge status={selectedDetail.validation_report.is_valid ? 'valid' : 'failed'} />
              </div>

              {selectedDetail.validation_report.errors.length === 0 ? (
                <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-center gap-2">
                  <CheckCircle2 className="w-5 h-5 shrink-0" />
                  All deterministic underwriting limits, deductible ratios, and document citations passed validation.
                </div>
              ) : (
                <div className="space-y-2">
                  {selectedDetail.validation_report.errors.map((err, i) => (
                    <div key={i} className="p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-sm">
                      <span className="font-semibold">[{err.code}]</span> {err.message}
                    </div>
                  ))}
                </div>
              )}

              {selectedDetail.validation_report.approval_reasons.length > 0 && (
                <div>
                  <h4 className="font-medium text-slate-700 text-sm mb-2">Human Governance Triggers</h4>
                  <ul className="space-y-2">
                    {selectedDetail.validation_report.approval_reasons.map((r, idx) => (
                      <li key={idx} className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-sm flex items-center gap-2">
                        <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
                        {r}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* 5. HUMAN APPROVAL CENTER */}
          {activeTab === 'approvals' && selectedDetail && (
            <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                <div>
                  <h3 className="font-semibold text-slate-800">
                    Human-in-the-Loop Underwriter Review — {selectedDetail.product_name}
                  </h3>
                  <p className="text-xs text-slate-500">Thread ID: {selectedDetail.thread_id}</p>
                </div>
                <StatusBadge status={selectedDetail.approval_status} />
              </div>

              {selectedDetail.review_reasons.length > 0 && (
                <div className="p-4 rounded-lg bg-amber-50 border border-amber-200 space-y-1.5">
                  <div className="font-semibold text-amber-900 text-sm">Why Human Sign-Off Was Triggered:</div>
                  {selectedDetail.review_reasons.map((reason, idx) => (
                    <div key={idx} className="text-sm text-amber-800">• {reason}</div>
                  ))}
                </div>
              )}

              {selectedDetail.approval_status === 'pending' ? (
                <div className="space-y-4 max-w-xl">
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">Reviewer Name / Role</label>
                    <input
                      type="text"
                      value={reviewerName}
                      onChange={(e) => setReviewerName(e.target.value)}
                      className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">Underwriter Review Notes</label>
                    <textarea
                      rows={3}
                      value={reviewNotes}
                      onChange={(e) => setReviewNotes(e.target.value)}
                      placeholder="Enter approval rationale or rejection feedback..."
                      className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => handleHumanDecision('approve')}
                      disabled={isSubmittingReview}
                      className="inline-flex items-center gap-2 px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white font-medium rounded-lg text-sm"
                    >
                      <CheckCircle2 className="w-4 h-4" />
                      Approve & Export Artifacts
                    </button>
                    <button
                      onClick={() => handleHumanDecision('reject')}
                      disabled={isSubmittingReview}
                      className="inline-flex items-center gap-2 px-4 py-2.5 bg-rose-600 hover:bg-rose-700 text-white font-medium rounded-lg text-sm"
                    >
                      <XCircle className="w-4 h-4" />
                      Reject Configuration
                    </button>
                  </div>
                </div>
              ) : (
                <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-700">
                  This workflow has already been resolved with status{' '}
                  <strong className="uppercase">{selectedDetail.approval_status}</strong>.
                </div>
              )}
            </div>
          )}

          {/* 6. EXPLORER & AUDIT HISTORY */}
          {activeTab === 'explorer' && (
            <div className="space-y-6">
              <div className="bg-white rounded-xl border border-slate-200 p-6">
                <h3 className="font-semibold text-slate-800 mb-4">Generated Configurations & Exports</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm text-left">
                    <thead>
                      <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                        <th className="py-2.5 px-3">Product</th>
                        <th className="py-2.5 px-3">Version</th>
                        <th className="py-2.5 px-3">Validation</th>
                        <th className="py-2.5 px-3">Approval</th>
                        <th className="py-2.5 px-3">Download Artifacts</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {configs.map((c) => (
                        <tr key={c.thread_id}>
                          <td className="py-3 px-3 font-medium">
                            {c.product_name} <span className="text-xs text-slate-400">({c.product_id})</span>
                          </td>
                          <td className="py-3 px-3">v{c.version}</td>
                          <td className="py-3 px-3"><StatusBadge status={c.validation_status} /></td>
                          <td className="py-3 px-3"><StatusBadge status={c.approval_status} /></td>
                          <td className="py-3 px-3 space-x-2">
                            {c.approval_status === 'approved' ? (
                              <>
                                <a
                                  href={`${API_BASE}/api/exports/${c.thread_id}/json`}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 px-2.5 py-1 bg-indigo-50 text-indigo-700 rounded text-xs font-medium hover:bg-indigo-100"
                                >
                                  <Download className="w-3.5 h-3.5" /> JSON
                                </a>
                                <a
                                  href={`${API_BASE}/api/exports/${c.thread_id}/pdf`}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 px-2.5 py-1 bg-emerald-50 text-emerald-700 rounded text-xs font-medium hover:bg-emerald-100"
                                >
                                  <Download className="w-3.5 h-3.5" /> PDF
                                </a>
                              </>
                            ) : (
                              <span className="text-xs text-slate-400">Available after approval</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-6">
                <h3 className="font-semibold text-slate-800 mb-4">Immutable Approval & Version Audit Trail</h3>
                <div className="space-y-3">
                  {auditLogs.map((log) => (
                    <div key={log.id} className="p-3.5 rounded-lg border border-slate-200 text-sm flex items-center justify-between">
                      <div>
                        <span className="font-semibold">{log.product_id}</span> • v{log.version} •{' '}
                        <span className="text-slate-500">by {log.reviewer}</span>
                        {log.notes && <p className="text-xs text-slate-600 mt-1">{log.notes}</p>}
                      </div>
                      <StatusBadge status={log.action} />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 7. AGENT EXECUTION MONITOR */}
          {activeTab === 'traces' && selectedDetail && (
            <div className="bg-white rounded-xl border border-slate-200 p-6">
              <h3 className="font-semibold text-slate-800 mb-4">
                LangGraph Multi-Agent Execution Timeline ({selectedDetail.thread_id})
              </h3>
              <div className="space-y-4">
                {selectedDetail.traces.map((t, index) => (
                  <div key={index} className="flex items-start gap-3 p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="w-7 h-7 rounded-full bg-indigo-600 text-white text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                      {index + 1}
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-sm text-slate-900">{t.agent}</span>
                        <StatusBadge status={t.status} />
                      </div>
                      <p className="text-sm text-slate-600 mt-1">{t.summary}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

function KpiCard({ title, value, icon }: { title: string; value: number; icon: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 flex items-center justify-between">
      <div>
        <div className="text-xs font-medium text-slate-500">{title}</div>
        <div className="text-2xl font-bold text-slate-900 mt-1">{value}</div>
      </div>
      <div className="p-2.5 rounded-lg bg-slate-50">{icon}</div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let classes = 'bg-slate-100 text-slate-700';
  if (['valid', 'approved', 'completed', 'auto_approved', 'processed', 'indexed'].includes(s)) {
    classes = 'bg-emerald-100 text-emerald-800';
  } else if (['pending', 'pending_review', 'awaiting_approval'].includes(s)) {
    classes = 'bg-amber-100 text-amber-800';
  } else if (['failed', 'rejected'].includes(s)) {
    classes = 'bg-rose-100 text-rose-800';
  }
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold capitalize ${classes}`}>
      {status.replace('_', ' ')}
    </span>
  );
}

function RuleListCard({ title, rules }: { title: string; rules: { rule_id: string; description: string; source_reference: { page: number } | null }[] }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5">
      <h4 className="font-semibold text-slate-800 mb-3">{title} ({rules.length})</h4>
      <div className="space-y-2.5">
        {rules.map((r) => (
          <div key={r.rule_id} className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-xs">
            <div className="font-semibold text-indigo-700">
              {r.rule_id} {r.source_reference ? `(p.${r.source_reference.page})` : ''}
            </div>
            <p className="text-slate-700 mt-0.5">{r.description}</p>
          </div>
        ))}
        {rules.length === 0 && <p className="text-xs text-slate-400">None specified.</p>}
      </div>
    </div>
  );
}