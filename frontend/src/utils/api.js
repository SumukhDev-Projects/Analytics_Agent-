/**
 * utils/api.js — All backend calls centralized here.
 */
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const api = axios.create({ baseURL: API_URL, timeout: 120000 })

// Sources
export const createSource      = async (d)  => (await api.post('/sources', d)).data
export const listSources       = async ()   => (await api.get('/sources')).data
export const deleteSource      = async (id) => (await api.delete(`/sources/${id}`)).data
export const getSourceSchema   = async (id) => (await api.get(`/sources/${id}/schema`)).data

// Conversations
export const createConversation   = async (d)  => (await api.post('/conversations', d)).data
export const listConversations    = async ()   => (await api.get('/conversations')).data
export const getConversationResults = async (id) => (await api.get(`/conversations/${id}/results`)).data

// Ask
export const askQuestion = async (conversationId, question) =>
  (await api.post('/ask', { conversation_id: conversationId, question })).data

export const getResult = async (id) => (await api.get(`/results/${id}`)).data

// Stats
export const getStats = async () => (await api.get('/stats')).data
