import React, { useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import Sidebar from './components/Sidebar';
import Navbar from './components/Navbar';

import Login from './pages/Login';
import Register from './pages/Register';
import Dashboard from './pages/Dashboard';
import Materials from './pages/Materials';
import TopicMap from './pages/TopicMap';
import DiagnosticQuiz from './pages/DiagnosticQuiz';
import GapReport from './pages/GapReport';
import RevisionPlan from './pages/RevisionPlan';
import StudyTutor from './pages/StudyTutor';
import Progress from './pages/Progress';
import Settings from './pages/Settings';

const PAGE_META = {
  '/': { title: 'Dashboard', subtitle: 'Your study doctor command center' },
  '/materials': { title: 'Study Materials', subtitle: 'Upload syllabi, notes, and inspect RAG chunks' },
  '/topics': { title: 'Topic Intelligence', subtitle: 'Syllabus hierarchy and past-paper frequency' },
  '/quiz': { title: 'Diagnostic Quiz', subtitle: 'Source-grounded assessments with citations' },
  '/gap-report': { title: 'Gap Report', subtitle: 'Primary knowledge gap diagnosis & priorities' },
  '/revision': { title: 'Revision Planner', subtitle: 'Adaptive, time-bound study schedule' },
  '/tutor': { title: 'AI Study Tutor', subtitle: 'Strict RAG answers from your uploaded notes' },
  '/progress': { title: 'Progress Analytics', subtitle: 'Mastery trends and attempt history' },
  '/settings': { title: 'Settings', subtitle: 'Student profile and exam preferences' },
};

function AppShell() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();
  const meta = PAGE_META[location.pathname] || PAGE_META['/'];

  return (
    <div className="min-h-screen bg-slate-50">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="lg:pl-64">
        <Navbar
          onMenuClick={() => setSidebarOpen(true)}
          pageTitle={meta.title}
          subtitle={meta.subtitle}
        />
        <main className="mx-auto max-w-7xl p-4 sm:p-6">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/materials" element={<Materials />} />
            <Route path="/topics" element={<TopicMap />} />
            <Route path="/quiz" element={<DiagnosticQuiz />} />
            <Route path="/gap-report" element={<GapReport />} />
            <Route path="/revision" element={<RevisionPlan />} />
            <Route path="/tutor" element={<StudyTutor />} />
            <Route path="/progress" element={<Progress />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Toaster position="top-right" toastOptions={{ duration: 3500 }} />
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/*" element={<AppShell />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
