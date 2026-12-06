import React from 'react';
import { useLang } from '@/lib/LanguageContext';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CalendarDays, MapPin, Users, ArrowRight } from 'lucide-react';

const events = [
  {
    title: { es: 'Toxina Botulínica Avanzada', en: 'Advanced Botulinum Toxin' },
    date: { es: '15–17 Jun 2026', en: 'Jun 15–17, 2026' },
    month: { es: 'JUN', en: 'JUN' },
    day: '15',
    location: 'Madrid, España',
    spots: 12,
    level: { es: 'Intermedio', en: 'Intermediate' },
  },
  {
    title: { es: 'Ácido Hialurónico: Master Class', en: 'Hyaluronic Acid: Master Class' },
    date: { es: '1–5 Jul 2026', en: 'Jul 1–5, 2026' },
    month: { es: 'JUL', en: 'JUL' },
    day: '01',
    location: 'Barcelona, España',
    spots: 8,
    level: { es: 'Avanzado', en: 'Advanced' },
  },
  {
    title: { es: 'Armonización Facial Integral', en: 'Comprehensive Facial Harmonization' },
    date: { es: '20–23 Sep 2026', en: 'Sep 20–23, 2026' },
    month: { es: 'SEP', en: 'SEP' },
    day: '20',
    location: 'Lisboa, Portugal',
    spots: 15,
    level: { es: 'Experto', en: 'Expert' },
  },
  {
    title: { es: 'Anatomía Aplicada', en: 'Applied Anatomy' },
    date: { es: '10–12 Oct 2026', en: 'Oct 10–12, 2026' },
    month: { es: 'OCT', en: 'OCT' },
    day: '10',
    location: 'Madrid, España',
    spots: 20,
    level: { es: 'Fundamentos', en: 'Foundations' },
  },
  {
    title: { es: 'Hilos Tensores PDO', en: 'PDO Thread Lifting' },
    date: { es: '5–6 Nov 2026', en: 'Nov 5–6, 2026' },
    month: { es: 'NOV', en: 'NOV' },
    day: '05',
    location: 'Valencia, España',
    spots: 10,
    level: { es: 'Intermedio', en: 'Intermediate' },
  },
  {
    title: { es: 'Mesoterapia y Bioestimulación', en: 'Mesotherapy & Biostimulation' },
    date: { es: '1–2 Dic 2026', en: 'Dec 1–2, 2026' },
    month: { es: 'DIC', en: 'DIC' },
    day: '01',
    location: 'Madrid, España',
    spots: 18,
    level: { es: 'Fundamentos', en: 'Foundations' },
  },
];

export default function Calendar() {
  const { t, lang } = useLang();

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Schedule —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('calendar', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('calendar', 'subtitle')}
          </p>
        </div>
      </div>

      {/* Events */}
      <div className="max-w-4xl mx-auto px-6 py-20 space-y-4">
        {events.map((event, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 15 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.4, delay: i * 0.06 }}
            className="group flex flex-col sm:flex-row sm:items-center gap-5 bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 hover:shadow-lg transition-all duration-300 p-6 sm:p-7"
          >
            {/* Date block */}
            <div className="w-14 h-14 bg-[#3D5A80] flex flex-col items-center justify-center shrink-0">
              <span className="font-body text-xs font-semibold text-white/50 tracking-widest">{event.month[lang]}</span>
              <span className="font-display text-xl font-light text-white leading-none">{event.day}</span>
            </div>

            {/* Info */}
            <div className="flex-1 min-w-0">
              <div className="mb-1.5">
                <span className="font-body text-xs font-semibold text-[#8B6F9E] border border-[#8B6F9E]/25 px-2 py-0.5 bg-[#8B6F9E]/5">
                  {event.level[lang]}
                </span>
              </div>
              <h3 className="font-display text-xl font-medium text-[#1A2D45] mb-2 group-hover:text-[#3D5A80] transition-colors">
                {event.title[lang]}
              </h3>
              <div className="flex flex-wrap gap-5 text-xs text-[#3D5A80]/55 font-body font-light tracking-wide">
                <span className="flex items-center gap-1.5">
                  <CalendarDays className="w-3.5 h-3.5 text-[#3D5A80]/40" />
                  {event.date[lang]}
                </span>
                <span className="flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-[#3D5A80]/40" />
                  {event.location}
                </span>
                <span className="flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-[#3D5A80]/40" />
                  {event.spots} {t('calendar', 'spots')}
                </span>
              </div>
            </div>

            {/* CTA */}
            <Link
              to="/contacto"
              className="flex items-center gap-2 px-6 py-3 bg-[#3D5A80] hover:bg-[#2d4a70] text-white font-body text-xs font-semibold tracking-widest uppercase transition-all duration-300 shrink-0"
            >
              {t('calendar', 'register')}
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </motion.div>
        ))}
      </div>
    </div>
  );
}