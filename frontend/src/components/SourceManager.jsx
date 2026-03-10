/**
 * components/SourceManager.jsx
 * ----------------------------
 * Manage data source connections + show DB schema explorer.
 */

import { useState } from 'react'
import { Plus, Database, Trash2, Loader, CheckCircle, ChevronDown, ChevronUp } from 'lucide-react'
import toast from 'react-hot-toast'
import { createSource, deleteSource, getSourceSchema } from '../utils/api'

export default function SourceManager({ sources, onSourcesChanged }) {
  const [creating, setCreating] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ name: '', description: '', conn_string: '' })
  const [expandedSchemas, setExpandedSchemas] = useState({})

  const handleSave = async () => {
    if (!form.name || !form.conn_string) { toast.error('Name and connection string required'); return }
    setSaving(true)
    try {
      await createSource(form)
      toast.success('Source added!')
      setCreating(false)
      setForm({ name: '', description: '', conn_string: '' })
      onSourcesChanged()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Connection failed')
    } finally { setSaving(false) }
  }

  const handleDelete = async (id, name) => {
    if (!confirm(`Delete "${name}"?`)) return
    await deleteSource(id)
    toast.success('Deleted')
    onSourcesChanged()
  }

  const toggleSchema = async (id) => {
    if (expandedSchemas[id]) {
      setExpandedSchemas(prev => ({ ...prev, [id]: null }))
      return
    }
    try {
      const { schema } = await getSourceSchema(id)
      setExpandedSchemas(prev => ({ ...prev, [id]: schema }))
    } catch { toast.error('Failed to load schema') }
  }

  return (
    <div className="space-y-5 max-w-2xl">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Data Sources</h2>
          <p className="text-gray-400 text-sm mt-0.5">Connect PostgreSQL databases for the agent to analyze.</p>
        </div>
        {!creating && (
          <button onClick={() => setCreating(true)} className="btn-primary">
            <Plus size={15} /> Add Source
          </button>
        )}
      </div>

      {/* Sample DB helper */}
      <div className="card border-emerald-500/20 bg-emerald-500/5">
        <p className="text-sm font-medium text-emerald-300 mb-1">🚀 Included sample database</p>
        <p className="text-xs text-gray-400 mb-2">SaaS metrics database pre-seeded with customers, revenue, usage events, and support tickets.</p>
        <code className="text-xs bg-gray-900 px-3 py-2 rounded block text-emerald-300 mb-2">
          postgresql://saas:saas_secret@sample_db:5432/saas_metrics
        </code>
        <button onClick={() => {
          setForm({ name: 'Sample SaaS Metrics DB', description: 'Included demo with 800 customers, revenue data, usage events', conn_string: 'postgresql://saas:saas_secret@sample_db:5432/saas_metrics' })
          setCreating(true)
        }} className="text-xs text-emerald-400 hover:text-emerald-300 underline">
          Pre-fill form →
        </button>
      </div>

      {/* Create form */}
      {creating && (
        <div className="card space-y-4">
          <h3 className="font-semibold text-white">New Data Source</h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Name *</label>
              <input className="input" placeholder="e.g. Production DB"
                value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
            </div>
            <div>
              <label className="label">Description</label>
              <input className="input" placeholder="What data does this contain?"
                value={form.description} onChange={e => setForm(p => ({ ...p, description: e.target.value }))} />
            </div>
          </div>
          <div>
            <label className="label">Connection String *</label>
            <input className="input font-mono text-xs" placeholder="postgresql://user:password@host:5432/database"
              value={form.conn_string} onChange={e => setForm(p => ({ ...p, conn_string: e.target.value }))} />
            <p className="text-xs text-gray-600 mt-1">Tested before saving. Agent will only run SELECT queries.</p>
          </div>
          <div className="flex gap-3">
            <button onClick={handleSave} disabled={saving} className="btn-primary">
              {saving ? <><Loader size={14} className="animate-spin" /> Connecting...</> : <><CheckCircle size={14} /> Save & Test</>}
            </button>
            <button onClick={() => setCreating(false)} className="btn-ghost">Cancel</button>
          </div>
        </div>
      )}

      {/* Source list */}
      {sources.map(s => (
        <div key={s.id} className="card space-y-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-emerald-500/20 rounded-lg flex items-center justify-center shrink-0">
              <Database size={16} className="text-emerald-400" />
            </div>
            <div className="flex-1">
              <p className="font-medium text-white text-sm">{s.name}</p>
              {s.description && <p className="text-xs text-gray-500">{s.description}</p>}
            </div>
            <button onClick={() => toggleSchema(s.id)}
              className="btn-ghost py-1.5 text-xs">
              Schema {expandedSchemas[s.id] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
            </button>
            <button onClick={() => handleDelete(s.id, s.name)}
              className="text-gray-600 hover:text-red-400 transition-colors p-1">
              <Trash2 size={14} />
            </button>
          </div>

          {expandedSchemas[s.id] && (
            <div className="border-t border-gray-800 pt-3">
              <p className="text-xs text-gray-500 mb-2">Database Schema</p>
              <pre className="text-xs font-mono text-gray-400 bg-gray-950 rounded-lg p-3 overflow-x-auto max-h-48 border border-gray-800">
                {expandedSchemas[s.id]}
              </pre>
            </div>
          )}
        </div>
      ))}

      {sources.length === 0 && !creating && (
        <p className="text-center text-gray-600 text-sm">No sources yet.</p>
      )}
    </div>
  )
}
