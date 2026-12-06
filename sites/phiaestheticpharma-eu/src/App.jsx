import { Toaster } from "@/components/ui/toaster"
import { QueryClientProvider } from '@tanstack/react-query'
import { queryClientInstance } from '@/lib/query-client'
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import PageNotFound from './lib/PageNotFound';
import { LanguageProvider } from '@/lib/LanguageContext';

import MainLayout from '@/components/layout/MainLayout';
import Home from '@/pages/Home';
import Courses from '@/pages/Courses';
import Methodology from '@/pages/Methodology';
import Team from '@/pages/Team';
import Certifications from '@/pages/Certifications';
import Calendar from '@/pages/Calendar';
import Contact from '@/pages/Contact';
import Blog from '@/pages/Blog';

const AuthenticatedApp = () => {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/cursos" element={<Courses />} />
        <Route path="/metodologia" element={<Methodology />} />
        <Route path="/equipo" element={<Team />} />
        <Route path="/certificaciones" element={<Certifications />} />
        <Route path="/calendario" element={<Calendar />} />
        <Route path="/contacto" element={<Contact />} />
        <Route path="/blog" element={<Blog />} />
      </Route>
      <Route path="*" element={<PageNotFound />} />
    </Routes>
  );
};

function App() {
  return (
      <QueryClientProvider client={queryClientInstance}>
        <LanguageProvider>
          <Router>
            <AuthenticatedApp />
          </Router>
          <Toaster />
        </LanguageProvider>
      </QueryClientProvider>
  )
}

export default App