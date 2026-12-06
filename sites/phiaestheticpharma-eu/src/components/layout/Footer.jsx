import React from 'react';
import { Link } from 'react-router-dom';
import { useLang } from '@/lib/LanguageContext';
import { Mail, Phone, MapPin } from 'lucide-react';
import useVisitCounter from '@/hooks/useVisitCounter';

export default function Footer() {
  const { t, lang } = useLang();
  const visits = useVisitCounter();

  return (
    <footer className="bg-[#1A2D45] text-white/70">
      <div className="max-w-7xl mx-auto px-6 lg:px-10 pt-16 pb-8">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-12 mb-12">

          {/* Brand */}
          <div className="lg:col-span-1">
            <div className="font-display text-3xl font-light text-white mb-1">PHI</div>
            <p className="font-body text-xs text-white/50 leading-loose tracking-wide mb-4">
              {t('footer', 'tagline')}
            </p>
            <p className="font-body text-xs text-white/30 tracking-widest uppercase font-semibold">
              WAKE UP YOUR SKIN
            </p>
          </div>

          {/* Quick Links */}
          <div>
            <h4 className="font-body text-xs font-bold text-white mb-5 uppercase tracking-widest">
              {t('footer', 'quickLinks')}
            </h4>
            <div className="space-y-2.5 font-body text-xs">
              {[
                { to: '/cursos', key: 'courses' },
                { to: '/metodologia', key: 'methodology' },
                { to: '/certificaciones', key: 'certifications' },
                { to: '/calendario', key: 'calendar' },
                { to: '/blog', key: 'blog' },
              ].map(link => (
                <Link
                  key={link.to}
                  to={link.to}
                  className="block text-white/45 hover:text-white transition-colors duration-200 tracking-wide"
                >
                  {t('nav', link.key)}
                </Link>
              ))}
            </div>
          </div>

          {/* Contact */}
          <div>
            <h4 className="font-body text-xs font-bold text-white mb-5 uppercase tracking-widest">
              {t('footer', 'contactInfo')}
            </h4>
            <div className="space-y-3 font-body text-xs">
              {[
                { Icon: Mail, value: 'info@phiaestheticpharma.eu' },
                { Icon: Phone, value: '+34 722 243 008' },
                { Icon: MapPin, value: 'Jaime Beltrán 1, 46007 Valencia' },
              ].map(({ Icon, value }, i) => (
                <div key={i} className="flex items-start gap-2.5 text-white/45">
                  <Icon className="w-3.5 h-3.5 text-[#8B6F9E] shrink-0 mt-0.5" />
                  <span className="tracking-wide">{value}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Legal */}
          <div>
            <h4 className="font-body text-xs font-bold text-white mb-5 uppercase tracking-widest">
              {t('footer', 'legal')}
            </h4>
            <div className="space-y-2.5 font-body text-xs">
              <a href="#" className="block text-white/45 hover:text-white transition-colors tracking-wide">{t('footer', 'privacy')}</a>
              <a href="#" className="block text-white/45 hover:text-white transition-colors tracking-wide">{t('footer', 'terms')}</a>
            </div>
          </div>
        </div>

        {/* Bottom bar */}
        <div className="border-t border-white/10 pt-6 text-center">
          <p className="font-body text-xs text-white/30 tracking-widest">
            © {new Date().getFullYear()} PHI Aesthetic Pharma SL — {t('footer', 'rights')}
          </p>
          {visits !== null && (
            <p className="font-body text-xs text-white/40 tracking-widest mt-2">
              {lang === 'en' ? 'Visits' : 'Visitas'}: {visits.toLocaleString('es-ES')}
            </p>
          )}
        </div>
      </div>
    </footer>
  );
}