import React, { useState, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useLang } from '@/lib/LanguageContext';
import { Menu, X, Globe } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const navItems = [
  { path: '/', key: 'home' },
  { path: '/cursos', key: 'courses' },
  { path: '/metodologia', key: 'methodology' },
  { path: '/equipo', key: 'team' },
  { path: '/certificaciones', key: 'certifications' },
  { path: '/calendario', key: 'calendar' },
  { path: '/blog', key: 'blog' },
  { path: '/contacto', key: 'contact' },
];

export default function Navbar() {
  const { t, lang, toggleLang } = useLang();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener('scroll', onScroll);
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => setOpen(false), [location]);

  return (
    <nav className={`fixed top-0 left-0 right-0 z-50 transition-all duration-500 ${
      scrolled
        ? 'bg-white/95 backdrop-blur-xl shadow-sm border-b border-[#E0E0E8]'
        : 'bg-white/90 backdrop-blur-md border-b border-[#E0E0E8]'
    }`}>
      <div className="max-w-7xl mx-auto px-6 lg:px-10">
        <div className="flex items-center justify-between h-16">

          {/* Logo */}
          <Link to="/" className="flex items-center gap-3 group">
            <img
              src="/img/b08a72b05_240x100logo.png"
              alt="PHI Aesthetic Pharma"
              className="h-10 w-auto object-contain"
            />
          </Link>

          {/* Desktop Nav */}
          <div className="hidden lg:flex items-center gap-0">
            {navItems.map(item => (
              <Link
                key={item.path}
                to={item.path}
                className={`relative px-3 py-2 font-body text-xs font-semibold tracking-widest uppercase transition-all duration-200 ${
                  location.pathname === item.path
                    ? 'text-[#3D5A80]'
                    : 'text-[#1A2D45]/60 hover:text-[#3D5A80]'
                }`}
              >
                {t('nav', item.key)}
                {location.pathname === item.path && (
                  <motion.span
                    layoutId="nav-indicator"
                    className="absolute bottom-0 left-2 right-2 h-0.5 bg-[#8B6F9E]"
                  />
                )}
              </Link>
            ))}
          </div>

          {/* Right controls */}
          <div className="flex items-center gap-3">
            <button
              onClick={toggleLang}
              className="flex items-center gap-1.5 px-3 py-1.5 border border-[#3D5A80]/20 hover:border-[#3D5A80] text-[#3D5A80] font-body text-xs font-semibold tracking-widest transition-all duration-200"
            >
              <Globe className="w-3 h-3" />
              {lang === 'es' ? 'EN' : 'ES'}
            </button>
            <button
              onClick={() => setOpen(!open)}
              className="lg:hidden p-2 text-[#3D5A80]"
            >
              {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>
      </div>

      {/* Mobile menu */}
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="lg:hidden bg-white border-t border-[#E0E0E8] overflow-hidden"
          >
            <div className="px-6 py-4 space-y-1">
              {navItems.map(item => (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`block px-4 py-2.5 font-body text-xs font-semibold tracking-widest uppercase transition-all duration-200 ${
                    location.pathname === item.path
                      ? 'text-[#3D5A80] bg-[#F2F2F5]'
                      : 'text-[#1A2D45]/60 hover:text-[#3D5A80] hover:bg-[#F2F2F5]'
                  }`}
                >
                  {t('nav', item.key)}
                </Link>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </nav>
  );
}