import React from 'react';
import { Link } from 'react-router-dom';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';
import { Clock, ArrowRight, Syringe, Sparkles, HeartPulse, Brain, Stethoscope, Microscope } from 'lucide-react';
import SectionHeader from '@/components/shared/SectionHeader';

const courses = [
  {
    title: { es: 'Toxina Botulínica Avanzada', en: 'Advanced Botulinum Toxin' },
    desc: { es: 'Técnicas avanzadas de aplicación para resultados naturales y armoniosos.', en: 'Advanced application techniques for natural and harmonious results.' },
    duration: { es: '3 días', en: '3 days' },
    level: 'intermediate',
    icon: Syringe,
  },
  {
    title: { es: 'Ácido Hialurónico: Master Class', en: 'Hyaluronic Acid: Master Class' },
    desc: { es: 'Dominio completo de técnicas de relleno facial con ácido hialurónico.', en: 'Complete mastery of facial filler techniques with hyaluronic acid.' },
    duration: { es: '5 días', en: '5 days' },
    level: 'advanced',
    icon: Sparkles,
  },
  {
    title: { es: 'Armonización Facial Integral', en: 'Comprehensive Facial Harmonization' },
    desc: { es: 'Enfoque holístico para la armonización facial completa.', en: 'Holistic approach to complete facial harmonization.' },
    duration: { es: '4 días', en: '4 days' },
    level: 'expert',
    icon: HeartPulse,
  },
  {
    title: { es: 'Hilos Tensores PDO', en: 'PDO Thread Lifting' },
    desc: { es: 'Técnicas de lifting no quirúrgico con hilos tensores.', en: 'Non-surgical lifting techniques with tensor threads.' },
    duration: { es: '2 días', en: '2 days' },
    level: 'intermediate',
    icon: Brain,
  },
  {
    title: { es: 'Mesoterapia y Bioestimulación', en: 'Mesotherapy & Biostimulation' },
    desc: { es: 'Protocolos de rejuvenecimiento mediante bioestimuladores dérmicos.', en: 'Rejuvenation protocols using dermal biostimulators.' },
    duration: { es: '2 días', en: '2 days' },
    level: 'beginner',
    icon: Stethoscope,
  },
  {
    title: { es: 'Anatomía Aplicada', en: 'Applied Anatomy' },
    desc: { es: 'Conocimiento anatómico esencial para procedimientos seguros.', en: 'Essential anatomical knowledge for safe procedures.' },
    duration: { es: '3 días', en: '3 days' },
    level: 'beginner',
    icon: Microscope,
  },
];

const levelConfig = {
  beginner: { label: { es: 'Fundamentos', en: 'Foundations' }, color: 'text-emerald-600', dot: 'bg-emerald-500', bg: 'bg-emerald-50 border-emerald-200' },
  intermediate: { label: { es: 'Intermedio', en: 'Intermediate' }, color: 'text-sky-600', dot: 'bg-sky-500', bg: 'bg-sky-50 border-sky-200' },
  advanced: { label: { es: 'Avanzado', en: 'Advanced' }, color: 'text-violet-600', dot: 'bg-violet-500', bg: 'bg-violet-50 border-violet-200' },
  expert: { label: { es: 'Expert', en: 'Expert' }, color: 'text-amber-600', dot: 'bg-amber-500', bg: 'bg-amber-50 border-amber-200' },
};

export default function Courses() {
  const { t, lang } = useLang();

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Academy —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('courses', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('courses', 'subtitle')}
          </p>
        </div>
      </div>

      {/* Grid */}
      <div className="max-w-5xl mx-auto px-6 py-20">
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {courses.map((course, i) => {
            const Icon = course.icon;
            const lvl = levelConfig[course.level];
            return (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.4, delay: i * 0.07 }}
                className="group bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 hover:shadow-lg hover:-translate-y-0.5 transition-all duration-300 overflow-hidden"
              >
                <div className="h-0.5 bg-[#3D5A80]" />
                <div className="p-7">
                  <div className="flex items-start justify-between mb-5">
                    <div className="w-11 h-11 bg-[#F2F2F5] border border-[#E0E0E8] flex items-center justify-center">
                      <Icon className="w-4 h-4 text-[#3D5A80]" />
                    </div>
                    <span className={`px-2.5 py-0.5 border text-xs font-body font-semibold rounded-sm ${lvl.bg} ${lvl.color}`}>
                      {lvl.label[lang]}
                    </span>
                  </div>

                  <h3 className="font-display text-lg font-medium text-[#1A2D45] mb-2 group-hover:text-[#3D5A80] transition-colors">
                    {course.title[lang]}
                  </h3>
                  <div className="w-6 h-0.5 bg-[#8B6F9E]/40 mb-3 group-hover:w-10 transition-all duration-300" />
                  <p className="font-body text-xs text-[#3D5A80]/60 leading-loose font-light tracking-wide mb-5">
                    {course.desc[lang]}
                  </p>

                  <div className="flex items-center justify-between pt-4 border-t border-[#E8E8EF]">
                    <div className="flex items-center gap-1.5 text-[#3D5A80]/50">
                      <Clock className="w-3.5 h-3.5" />
                      <span className="font-body text-xs tracking-wide">{course.duration[lang]}</span>
                    </div>
                    <Link
                      to="/contacto"
                      className="flex items-center gap-1.5 font-body text-xs font-semibold text-[#3D5A80] hover:text-[#1A2D45] tracking-widest uppercase transition-colors"
                    >
                      {t('courses', 'moreInfo')}
                      <ArrowRight className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
              </motion.div>
            );
          })}
        </div>
      </div>
    </div>
  );
}