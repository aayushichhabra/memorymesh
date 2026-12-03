import { useEffect, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import coseBilkent from 'cytoscape-cose-bilkent';
import './App.css';

cytoscape.use(coseBilkent);

interface CytoElement {
  data: {
    id: string;
    label?: string;
    fact?: string;
    subject?: string;
    confidence?: number;
    status?: string;
    color?: string;
    source?: string;
    target?: string;
    relation?: string;
    strength?: number;
  };
}

interface MemoryNode {
  id: string;
  fact: string;
  subject: string;
  predicate: string;
  object: string;
  confidence: number;
  provenance: {
    source_name: string;
    source_type: string;
    extracted_at: string;
    extractor_confidence: number;
    raw_text: string;
  };
  temporal: {
    valid_from: string;
    valid_until: string | null;
    superseded_by: string | null;
    status: string;
  };
  context: Record<string, any>;
  tags: string[];
  created_at: string;
  updated_at: string;
}

interface QueryResult {
  node: MemoryNode;
  relevance_score: number;
  explanation: string;
}

interface IngestionResponse {
  node_id: string;
  action: string;
  message: string;
  affected_nodes: string[];
}

const API_BASE = 'http://localhost:8000';

const DEMO_SCENARIOS = [
  { text: "Server A uses Python 3.10", source: "Config Doc v1" },
  { text: "Server A migrated to Python 3.12", source: "Migration Log" },
  { text: "Refund policy allows 30 days", source: "Policy Doc v1" },
  { text: "Refund policy allows 60 days for premium users", source: "Policy Update v2" },
  { text: "User lives in NYC", source: "Profile Import" },
  { text: "User moved to San Francisco", source: "Address Update" },
  { text: "User travels to London", source: "Travel Booking" },
];

const STATUS_COLORS = {
  currently_valid: '#10B981',
  historically_valid: '#F59E0B',
  superseded: '#6B7280',
  contradicted: '#EF4444',
  rejected: '#9CA3AF',
};

const STATUS_LABELS = {
  currently_valid: '✓ Currently Valid',
  historically_valid: '⟳ Historically Valid',
  superseded: '⇢ Superseded',
  contradicted: '✗ Contradicted',
  rejected: '⊘ Rejected',
};

function App() {
  const cyRef = useRef<cytoscape.Core | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [graphData, setGraphData] = useState<{nodes: CytoElement[], edges: CytoElement[]}>({nodes: [], edges: []});
  const [feed, setFeed] = useState<Array<{id: string, text: string, source: string, action: string, timestamp: string}>>([]);
  const [selectedNode, setSelectedNode] = useState<MemoryNode | null>(null);
  const [query, setQuery] = useState('');
  const [newFactText, setNewFactText] = useState('');
  const [newFactSource, setNewFactSource] = useState('');
  const [atTime, setAtTime] = useState('');
  const [queryResults, setQueryResults] = useState<QueryResult[]>([]);
  const [naiveResults, setNaiveResults] = useState<QueryResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [stats, setStats] = useState<any>(null);

  useEffect(() => {
    if (containerRef.current && !cyRef.current) {
      const cy = cytoscape({
        container: containerRef.current,
        elements: [],
        style: [
          {
            selector: 'node',
            style: {
              'label': 'data(label)',
              'background-color': 'data(color)',
              'color': '#fff',
              'font-size': '12px',
              'text-valign': 'center',
              'text-halign': 'center',
              'width': '120px',
              'height': '60px',
              'shape': 'round-rectangle',
              'padding': '10px',
              'text-wrap': 'wrap',
              'text-max-width': '100px',
              'border-width': 2,
              'border-color': '#fff',
              'box-shadow': '0 2px 8px rgba(0,0,0,0.15)',
            }
          },
          {
            selector: 'node:selected',
            style: {
              'border-color': '#3B82F6',
              'border-width': 4,
            }
          },
          {
            selector: 'edge',
            style: {
              'width': 2,
              'line-color': 'data(color)',
              'target-arrow-color': 'data(color)',
              'target-arrow-shape': 'triangle',
              'curve-style': 'bezier',
              'label': 'data(relation)',
              'font-size': '10px',
              'color': '#666',
              'text-background-color': '#fff',
              'text-background-opacity': 0.8,
              'text-background-padding': '2px',
            }
          },
          {
            selector: 'edge[relation="contradicts"]',
            style: {
              'line-style': 'dashed',
              'line-color': '#EF4444',
              'target-arrow-color': '#EF4444',
            }
          },
        ],
        layout: {
          name: 'cose-bilkent',
          animate: true,
          animationDuration: 500,
          nodeDimensionsIncludeLabels: true,
          idealEdgeLength: 150,
          nodeRepulsion: 4000,
          edgeElasticity: 0.45,
          nestingFactor: 0.1,
          gravity: 0.25,
          numIter: 2500,
          tile: true,
          tilingPaddingVertical: 10,
          tilingPaddingHorizontal: 10,
        },
        minZoom: 0.3,
        maxZoom: 2,
      });

      cy.on('tap', 'node', (evt) => {
        const nodeId = evt.target.id();
        fetchNodeDetails(nodeId);
      });

      cy.on('tap', (evt) => {
        if (evt.target === cy) {
          setSelectedNode(null);
        }
      });

      cyRef.current = cy;
      fetchGraph();
      fetchStats();
    }
  }, []);

  const deleteAllMemory = async () => {
    if (!confirm('Delete ALL facts? This cannot be undone.')) return;
    setLoading(true);
    try {
      await fetch(`${API_BASE}/memory`, { method: 'DELETE' });
      fetchGraph();
      fetchStats();
      setFeed([]);
      setQueryResults([]);
      setNaiveResults([]);
    } catch (e) {
      console.error('Failed to delete memory', e);
    } finally {
      setLoading(false);
    }
  };

  const fetchGraph = async (subject?: string) => {
    try {
      const url = subject ? `${API_BASE}/graph/cytoscape?subject=${subject}` : `${API_BASE}/graph/cytoscape`;
      const res = await fetch(url);
      const data = await res.json();
      setGraphData(data);
      if (cyRef.current) {
        cyRef.current.elements().remove();
        cyRef.current.add(data.elements);
        cyRef.current.layout({name: 'cose-bilkent', animate: true}).run();
      }
    } catch (e) {
      console.error('Failed to fetch graph', e);
    }
  };

  const fetchStats = async () => {
    try {
      const res = await fetch(`${API_BASE}/stats`);
      const data = await res.json();
      setStats(data);
    } catch (e) {
      console.error('Failed to fetch stats', e);
    }
  };

  const fetchNodeDetails = async (nodeId: string) => {
    try {
      const res = await fetch(`${API_BASE}/memory/${nodeId}`);
      const node = await res.json();
      setSelectedNode(node);
    } catch (e) {
      console.error('Failed to fetch node', e);
    }
  };

  const fetchHistory = async (nodeId: string) => {
    try {
      const res = await fetch(`${API_BASE}/history/${nodeId}`);
      const history = await res.json();
      if (selectedNode) {
        setSelectedNode({...selectedNode, _history: history});
      }
    } catch (e) {
      console.error('Failed to fetch history', e);
    }
  };

  const ingestFact = async (text: string, source: string) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/ingest`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text, source_name: source, source_type: 'user_input'})
      });
      const result = await res.json();
      
      setFeed(prev => [{
        id: result.node_id,
        text,
        source,
        action: result.action,
        timestamp: new Date().toLocaleTimeString()
      }, ...prev].slice(0, 20));
      
      fetchGraph();
      fetchStats();
    } catch (e) {
      console.error('Failed to ingest', e);
    } finally {
      setLoading(false);
    }
  };

  const runQuery = async () => {
    if (!query.trim()) return;
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/query`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({query, at_time: atTime || undefined, limit: 5})
      });
      const data = await res.json();
      setQueryResults(data.results);
      setNaiveResults(data.naive_rag_results);
    } catch (e) {
      console.error('Query failed', e);
    } finally {
      setLoading(false);
    }
  };

  const runDemoScenario = async (index: number) => {
    const scenario = DEMO_SCENARIOS[index];
    await ingestFact(scenario.text, scenario.source);
  };

  const runFullDemo = async () => {
    for (let i = 0; i < DEMO_SCENARIOS.length; i++) {
      await ingestFact(DEMO_SCENARIOS[i].text, DEMO_SCENARIOS[i].source);
      await new Promise(r => setTimeout(r, 800));
    }
  };

  const getStatusBadge = (status: string) => (
    <span 
      className="px-2 py-1 rounded text-xs font-medium"
      style={{backgroundColor: STATUS_COLORS[status as keyof typeof STATUS_COLORS] + '20', color: STATUS_COLORS[status as keyof typeof STATUS_COLORS]}}
    >
      {STATUS_LABELS[status as keyof typeof STATUS_LABELS] || status}
    </span>
  );

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-200 px-6 py-4">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">MemoryMesh</h1>
            <p className="text-sm text-gray-500">Conflict-Aware Long-Term AI Memory — SNH-AI-03</p>
          </div>
          <div className="flex gap-2">
            <button onClick={runFullDemo} disabled={loading} className="px-4 py-2 bg-purple-600 text-white rounded hover:bg-purple-700 disabled:opacity-50">
              Run Full Demo
            </button>
            <button onClick={fetchStats} className="px-4 py-2 bg-gray-200 text-gray-700 rounded hover:bg-gray-300">
              Refresh Stats
            </button>
            <button onClick={deleteAllMemory} disabled={loading} className="px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50">
              Delete All Facts
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left Panel: Ingestion Feed */}
          <div className="bg-white rounded-xl border border-gray-200 p-4 h-[calc(100vh-200px)] flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold">Ingestion Feed</h2>
              <span className="text-xs text-gray-500">{feed.length} events</span>
            </div>
            
            <div className="mb-4 p-3 bg-gray-50 rounded-lg">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyPress={(e) => e.key === 'Enter' && runQuery()}
                placeholder="Query memory... (e.g., 'What python version does Server A use?')"
                className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-purple-500 text-sm"
              />
              <div className="mt-2 flex gap-2">
                <input
                  type="datetime-local"
                  value={atTime}
                  onChange={(e) => setAtTime(e.target.value)}
                  className="flex-1 px-3 py-2 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-purple-500 text-sm"
                />
                <button onClick={runQuery} disabled={loading} className="px-3 py-1 bg-purple-600 text-white text-sm rounded hover:bg-purple-700">
                  Query
                </button>
              </div>
              {atTime && (
                <p className="text-xs text-gray-500 mt-1">Time-travel: querying memory as of {atTime}</p>
              )}
            </div>

            {/* Manual Ingestion Form */}
            <div className="mb-4 p-3 bg-blue-50 rounded-lg border border-blue-200">
              <p className="text-xs font-medium text-blue-800 mb-2">Add New Fact</p>
              <div className="space-y-2">
                <input
                  type="text"
                  value={newFactText}
                  onChange={(e) => setNewFactText(e.target.value)}
                  onKeyPress={(e) => e.key === 'Enter' && ingestFact(newFactText, newFactSource)}
                  placeholder="Fact to ingest (e.g., 'Database uses PostgreSQL 15')"
                  className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
                />
                <input
                  type="text"
                  value={newFactSource}
                  onChange={(e) => setNewFactSource(e.target.value)}
                  placeholder="Source name (e.g., 'DB Config')"
                  className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
                />
                <button 
                  onClick={() => ingestFact(newFactText, newFactSource)} 
                  disabled={loading || !newFactText.trim() || !newFactSource.trim()}
                  className="w-full px-3 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-50"
                >
                  Ingest Fact
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto space-y-2" id="feed">
              {feed.map(item => (
                <div key={item.id} className="p-3 bg-gray-50 rounded-lg border-l-4 border-purple-500 animate-slide-in">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1">
                      <p className="text-sm font-mono text-gray-800">{item.text}</p>
                      <p className="text-xs text-gray-500">Source: {item.source}</p>
                    </div>
                    <span className={`px-2 py-0.5 text-xs rounded font-medium whitespace-nowrap ${
                      item.action === 'replace' ? 'bg-green-100 text-green-700' :
                      item.action === 'modify' ? 'bg-yellow-100 text-yellow-700' :
                      item.action === 'coexist' ? 'bg-blue-100 text-blue-700' :
                      'bg-red-100 text-red-700'
                    }`}>
                      {item.action.toUpperCase()}
                    </span>
                  </div>
                  <p className="text-xs text-gray-400 mt-1">{item.timestamp}</p>
                </div>
              ))}
              {feed.length === 0 && (
                <p className="text-gray-400 text-center py-8">No ingestion events yet. Run demo or add facts.</p>
              )}
            </div>

            <div className="mt-4 space-y-2">
              <p className="text-xs text-gray-500">Quick Scenarios:</p>
              <div className="flex flex-wrap gap-2">
                {DEMO_SCENARIOS.map((s, i) => (
                  <button
                    key={i}
                    onClick={() => runDemoScenario(i)}
                    disabled={loading}
                    className="px-3 py-1 text-xs bg-white border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50"
                  >
                    {s.text.slice(0, 30)}...
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Right Panel: Memory Graph */}
          <div className="bg-white rounded-xl border border-gray-200 p-4 h-[calc(100vh-200px)] flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold">Memory Graph</h2>
              <div className="flex items-center gap-4 text-xs">
                <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{backgroundColor: '#10B981'}}></span>Valid</span>
                <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{backgroundColor: '#F59E0B'}}></span>Historical</span>
                <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{backgroundColor: '#EF4444'}}></span>Contradicted</span>
                <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{backgroundColor: '#6B7280'}}></span>Superseded</span>
              </div>
            </div>
            
            <div className="flex-1 cytoscape-container relative" ref={containerRef}>
              {loading && (
                <div className="absolute inset-0 flex items-center justify-center bg-white/80 z-10">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-purple-600"></div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Query Results Panel */}
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-xl border border-gray-200 p-4">
            <h3 className="font-semibold mb-3 flex items-center gap-2">
              <span className="px-2 py-0.5 bg-purple-100 text-purple-700 rounded text-xs">MemoryMesh</span>
              Conflict-Aware Results
            </h3>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {queryResults.length === 0 ? (
                <p className="text-gray-400 text-sm">Run a query to see results</p>
              ) : (
                queryResults.map((r, i) => (
                  <div key={i} className="p-3 bg-gray-50 rounded-lg border border-gray-200">
                    <div className="flex items-start justify-between">
                      <p className="text-sm text-gray-800">{r.node.fact}</p>
                      <span className="text-xs text-gray-500">{Math.round(r.relevance_score * 100)}%</span>
                    </div>
                    <div className="flex items-center gap-2 mt-1">
                      {getStatusBadge(r.node.temporal.status)}
                      <span className="text-xs text-gray-500">Confidence: {Math.round(r.node.confidence * 100)}%</span>
                    </div>
                    <p className="text-xs text-gray-500 mt-1">{r.explanation}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-gray-200 p-4">
            <h3 className="font-semibold mb-3 flex items-center gap-2">
              <span className="px-2 py-0.5 bg-orange-100 text-orange-700 rounded text-xs">Naive RAG</span>
              Baseline (Vector Search Only)
            </h3>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {naiveResults.length === 0 ? (
                <p className="text-gray-400 text-sm">Run a query to compare</p>
              ) : (
                naiveResults.map((r, i) => (
                  <div key={i} className="p-3 bg-gray-50 rounded-lg border border-gray-200">
                    <div className="flex items-start justify-between">
                      <p className="text-sm text-gray-800">{r.node.fact}</p>
                      <span className="text-xs text-gray-500">{Math.round(r.relevance_score * 100)}%</span>
                    </div>
                    <div className="flex items-center gap-2 mt-1">
                      {getStatusBadge(r.node.temporal.status)}
                      <span className="text-xs text-gray-500">Confidence: {Math.round(r.node.confidence * 100)}%</span>
                    </div>
                    <p className="text-xs text-gray-500 mt-1">{r.explanation}</p>
                    {r.node.temporal.status !== 'currently_valid' && (
                      <p className="text-xs text-red-600 mt-1">⚠️ Naive RAG returns outdated/contradicted info!</p>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Selected Node Detail */}
        {selectedNode && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4" onClick={() => setSelectedNode(null)}>
            <div className="bg-white rounded-xl max-w-2xl w-full max-h-[80vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
              <div className="p-4 border-b flex items-center justify-between">
                <h3 className="font-semibold">Fact Details</h3>
                <button onClick={() => setSelectedNode(null)} className="text-gray-400 hover:text-gray-600 text-xl">×</button>
              </div>
              <div className="p-4 space-y-4">
                <div>
                  <p className="font-medium text-gray-900">{selectedNode.fact}</p>
                  <div className="flex flex-wrap gap-2 mt-2">
                    {getStatusBadge(selectedNode.temporal.status)}
                    <span className="px-2 py-1 bg-gray-100 rounded text-xs">Confidence: {Math.round(selectedNode.confidence * 100)}%</span>
                    <span className="px-2 py-1 bg-gray-100 rounded text-xs">Subject: {selectedNode.subject}</span>
                  </div>
                </div>
                
                <div className="border-t pt-4">
                  <h4 className="font-medium mb-2">Provenance</h4>
                  <dl className="space-y-1 text-sm">
                    <div className="flex"><dt className="text-gray-500 w-32">Source:</dt><dd>{selectedNode.provenance.source_name}</dd></div>
                    <div className="flex"><dt className="text-gray-500 w-32">Type:</dt><dd>{selectedNode.provenance.source_type}</dd></div>
                    <div className="flex"><dt className="text-gray-500 w-32">Extracted:</dt><dd>{new Date(selectedNode.provenance.extracted_at).toLocaleString()}</dd></div>
                    <div className="flex"><dt className="text-gray-500 w-32">Extractor Conf:</dt><dd>{Math.round(selectedNode.provenance.extractor_confidence * 100)}%</dd></div>
                  </dl>
                </div>

                <div className="border-t pt-4">
                  <h4 className="font-medium mb-2">Temporal Validity</h4>
                  <dl className="space-y-1 text-sm">
                    <div className="flex"><dt className="text-gray-500 w-32">Valid From:</dt><dd>{new Date(selectedNode.temporal.valid_from).toLocaleString()}</dd></div>
                    {selectedNode.temporal.valid_until && (
                      <div className="flex"><dt className="text-gray-500 w-32">Valid Until:</dt><dd>{new Date(selectedNode.temporal.valid_until).toLocaleString()}</dd></div>
                    )}
                    {selectedNode.temporal.superseded_by && (
                      <div className="flex"><dt className="text-gray-500 w-32">Superseded By:</dt><dd className="font-mono text-xs">{selectedNode.temporal.superseded_by.slice(0, 8)}...</dd></div>
                    )}
                  </dl>
                </div>

                <div className="border-t pt-4">
                  <h4 className="font-medium mb-2">History Chain</h4>
                  {selectedNode._history && selectedNode._history.length > 0 ? (
                    <div className="space-y-2">
                      {selectedNode._history.map((n: any, i: number) => (
                        <div key={n.id} className="p-3 rounded-lg border flex items-center gap-3 animate-slide-in"
                             style={{backgroundColor: n.temporal.status === 'currently_valid' ? '#dcfce7' : n.temporal.status === 'superseded' ? '#f3f4f6' : '#fee2e2'}}>
                          <div className="flex items-center gap-1">
                            {i < selectedNode._history.length - 1 && <span className="text-gray-400 text-xs">↓ superseded by</span>}
                          </div>
                          <div className="flex-1">
                            <p className="text-sm font-medium text-gray-800">{n.fact}</p>
                            <div className="flex items-center gap-2">
                              {getStatusBadge(n.temporal.status)}
                              <span className="text-xs text-gray-500">{new Date(n.temporal.valid_from).toLocaleString()}</span>
                              {n.temporal.valid_until && <span className="text-xs text-gray-500">→ {new Date(n.temporal.valid_until).toLocaleString()}</span>}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <button 
                      onClick={() => fetchHistory(selectedNode.id)}
                      className="text-sm text-purple-600 hover:underline"
                    >
                      View full history chain
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Stats Bar */}
        {stats && (
          <div className="mt-6 grid grid-cols-5 gap-4">
            <div className="bg-white rounded-xl border border-gray-200 p-4 text-center">
              <p className="text-3xl font-bold text-purple-600">{stats.total_nodes}</p>
              <p className="text-sm text-gray-500">Total Facts</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-4 text-center">
              <p className="text-3xl font-bold text-green-600">{stats.currently_valid}</p>
              <p className="text-sm text-gray-500">Currently Valid</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-4 text-center">
              <p className="text-3xl font-bold text-yellow-600">{stats.superseded}</p>
              <p className="text-sm text-gray-500">Superseded</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-4 text-center">
              <p className="text-3xl font-bold text-red-600">{stats.contradicted}</p>
              <p className="text-sm text-gray-500">Contradicted</p>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-4 text-center">
              <p className="text-3xl font-bold text-blue-600">{stats.subjects}</p>
              <p className="text-sm text-gray-500">Subjects</p>
            </div>
          </div>
        )}
      </main>

      <style jsx global>{`
        @keyframes slide-in {
          from { opacity: 0; transform: translateX(-10px); }
          to { opacity: 1; transform: translateX(0); }
        }
        .animate-slide-in { animation: slide-in 0.3s ease-out; }
      `}</style>
    </div>
  );
}

export default App;