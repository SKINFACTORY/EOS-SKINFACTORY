import React from 'react';
import { Link } from 'react-router-dom';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';
import { ArrowRight, GraduationCap, BookOpen, Globe2, Award, FlaskConical, Eye, ShieldCheck, ArrowDown } from 'lucide-react';
import SectionHeader from '@/components/shared/SectionHeader';

const stats = [
  { value: '+500', labelKey: 'statsStudents', icon: GraduationCap },
  { value: '24', labelKey: 'statsCourses', icon: BookOpen },
  { value: '18', labelKey: 'statsCountries', icon: Globe2 },
  { value: '12+', labelKey: 'statsYears', icon: Award },
];

const pillars = [
  { icon: FlaskConical, titleKey: 'why1Title', textKey: 'why1Text' },
  { icon: Eye, titleKey: 'why2Title', textKey: 'why2Text' },
  { icon: ShieldCheck, titleKey: 'why3Title', textKey: 'why3Text' },
];

export default function Home() {
  const { t } = useLang();

  return (
    <div className="overflow-x-hidden">

      {/* ═══ HERO ═══ */}
      <section className="relative min-h-screen flex flex-col items-center justify-center overflow-hidden bg-[#F2F2F5]">

        {/* Geometric shapes - top right */}
        <div className="absolute top-0 right-0 pointer-events-none w-80 h-80 overflow-hidden">
          <div className="absolute top-0 right-0 w-48 h-48 bg-[#3D5A80]/12 transform rotate-12 translate-x-8 -translate-y-8" style={{clipPath: 'polygon(0 0, 100% 0, 100% 100%)'}} />
          <div className="absolute top-6 right-6 w-32 h-32 bg-[#8B6F9E]/18 transform -rotate-6" style={{clipPath: 'polygon(50% 0%, 100% 50%, 50% 100%, 0% 50%)'}} />
          <div className="absolute top-0 right-0 w-56 h-20 bg-[#3D5A80]/8 transform skew-y-3" />
        </div>

        {/* Geometric shapes - bottom left */}
        <div className="absolute bottom-0 left-0 pointer-events-none w-72 h-72 overflow-hidden">
          <div className="absolute bottom-0 left-0 w-40 h-40 bg-[#8B6F9E]/10 transform -rotate-12 -translate-x-6 translate-y-6" style={{clipPath: 'polygon(0 0, 100% 100%, 0 100%)'}} />
          <div className="absolute bottom-20 left-8 w-24 h-24 bg-[#3D5A80]/12" style={{clipPath: 'polygon(50% 0%, 100% 50%, 50% 100%, 0% 50%)'}} />
        </div>

        {/* Geometric shapes - top left */}
        <div className="absolute top-20 left-0 pointer-events-none">
          <div className="w-16 h-56 bg-[#3D5A80]/8 transform -skew-y-12 -translate-x-4" />
        </div>

        {/* Geometric shapes - bottom right */}
        <div className="absolute bottom-10 right-10 pointer-events-none">
          <div className="w-20 h-20 bg-[#8B6F9E]/12" style={{clipPath: 'polygon(50% 0%, 100% 50%, 50% 100%, 0% 50%)'}} />
        </div>

        <div className="relative z-10 max-w-5xl mx-auto px-6 text-center pt-28">
          {/* Eyebrow */}
          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#3D5A80] mb-4"
          >
            PHI AESTHETIC PHARMA
          </motion.p>

          {/* Medical badge */}
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.05 }}
            className="flex justify-center mb-8"
          >
            <span className="inline-flex items-center gap-2 px-5 py-2 border border-[#8B6F9E]/40 bg-[#8B6F9E]/8 font-body text-xs font-semibold tracking-widest uppercase text-[#8B6F9E]">
              <span className="w-1.5 h-1.5 rounded-full bg-[#8B6F9E] animate-pulse" />
              {t('home', 'heroTag')}
            </span>
          </motion.div>

          {/* Headline */}
          <motion.h1
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.1 }}
            className="font-display font-light text-[#1A2D45] leading-tight mb-3"
            style={{ fontSize: 'clamp(3rem, 8vw, 6.5rem)' }}
          >
            {t('home', 'heroTitle')}
          </motion.h1>

          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.6, delay: 0.3 }}
            className="font-display text-[#3D5A80] mb-8"
            style={{ fontSize: 'clamp(1.2rem, 2.5vw, 1.8rem)' }}
          >
            Wake Up Your Skin
          </motion.p>

          {/* Divider */}
          <motion.div
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{ duration: 0.5, delay: 0.4 }}
            className="w-16 h-0.5 bg-[#8B6F9E] mx-auto mb-8"
          />

          {/* Subheadline */}
          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.7, delay: 0.5 }}
            className="font-body font-light text-[#3D5A80]/70 max-w-xl mx-auto mb-12 leading-relaxed text-sm tracking-wide"
          >
            {t('home', 'heroSubtitle')}
          </motion.p>

          {/* Access notice */}
          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.6, delay: 0.6 }}
            className="font-body text-xs text-[#3D5A80]/50 tracking-wide mb-6"
          >
            ⚕ {t('home', 'heroBadge')}
          </motion.p>

          {/* CTAs */}
          <motion.div
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.7 }}
            className="flex flex-col sm:flex-row gap-4 justify-center"
          >
            <Link
              to="/cursos"
              className="inline-flex items-center gap-3 px-8 py-3.5 bg-[#3D5A80] hover:bg-[#2d4a70] text-white font-body text-xs font-semibold tracking-widest uppercase transition-all duration-300"
            >
              {t('home', 'heroCta')}
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              to="/metodologia"
              className="inline-flex items-center gap-3 px-8 py-3.5 border-2 border-[#3D5A80] text-[#3D5A80] hover:bg-[#3D5A80] hover:text-white font-body text-xs font-semibold tracking-widest uppercase transition-all duration-300"
            >
              {t('home', 'heroCtaSecondary')}
            </Link>
          </motion.div>

          {/* Scroll indicator */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.2 }}
            className="mt-20 flex flex-col items-center"
          >
            <motion.div animate={{ y: [0, 8, 0] }} transition={{ repeat: Infinity, duration: 2 }}>
              <ArrowDown className="w-5 h-5 text-[#3D5A80]/40" />
            </motion.div>
          </motion.div>
        </div>
      </section>

      {/* ═══ STATS STRIP ═══ */}
      <section className="bg-white border-y border-[#E0E0E8]">
        <div className="max-w-5xl mx-auto px-6 py-12 grid grid-cols-2 lg:grid-cols-4 gap-8">
          {stats.map((stat, i) => {
            const Icon = stat.icon;
            return (
              <motion.div
                key={stat.labelKey}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.4, delay: i * 0.08 }}
                className="text-center"
              >
                <Icon className="w-5 h-5 text-[#8B6F9E] mx-auto mb-3" />
                <div className="font-display text-4xl font-light text-[#1A2D45] mb-1">{stat.value}</div>
                <div className="font-body text-xs text-[#3D5A80]/60 tracking-widest uppercase">{t('home', stat.labelKey)}</div>
              </motion.div>
            );
          })}
        </div>
      </section>

      {/* ═══ ABOUT ═══ */}
      <section className="py-28 px-6 bg-[#F2F2F5]">
        <div className="max-w-5xl mx-auto grid lg:grid-cols-2 gap-16 items-center">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
          >
            <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-5">— About PHI —</p>
            <h2 className="font-display font-light text-[#1A2D45] leading-tight mb-4"
                style={{ fontSize: 'clamp(2rem, 4vw, 3rem)' }}>
              {t('home', 'aboutTitle')}
            </h2>
            <div className="w-10 h-0.5 bg-[#8B6F9E] mb-6" />
            <p className="font-body font-light text-[#3D5A80]/70 leading-loose text-sm tracking-wide">
              {t('home', 'aboutText')}
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
            className="relative"
          >
            <div className="relative overflow-hidden aspect-[4/3] bg-[#E8E8EF] border border-[#D0D0DC]">
              <img
                src="https://images.unsplash.com/photo-1576091160399-112ba8d25d1d?w=900&q=85"
                alt="PHI Aesthetic Pharma"
                className="w-full h-full object-cover opacity-80"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#3D5A80]/20 to-transparent" />
              <div className="absolute top-4 left-4 w-8 h-8 border-t-2 border-l-2 border-[#3D5A80]/50" />
              <div className="absolute bottom-4 right-4 w-8 h-8 border-b-2 border-r-2 border-[#8B6F9E]/50" />
            </div>
          </motion.div>
        </div>
      </section>

      {/* ═══ PILLARS ═══ */}
      <section className="py-28 px-6 bg-white">
        <div className="max-w-5xl mx-auto">
          <SectionHeader
            title={t('home', 'whyTitle')}
            tag="Nuestros Pilares"
          />
          <div className="grid md:grid-cols-3 gap-6">
            {pillars.map((p, i) => {
              const Icon = p.icon;
              return (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 20 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.5, delay: i * 0.1 }}
                  className="group bg-[#F2F2F5] border border-[#E0E0E8] p-8 hover:border-[#3D5A80]/30 hover:shadow-lg hover:-translate-y-0.5 transition-all duration-300"
                >
                  <div className="font-display text-5xl font-light text-[#3D5A80]/8 leading-none mb-3 select-none">
                    {String(i + 1).padStart(2, '0')}
                  </div>
                  <div className="w-10 h-10 rounded border border-[#3D5A80]/20 flex items-center justify-center mb-5 group-hover:border-[#3D5A80]/50 transition-colors">
                    <Icon className="w-4 h-4 text-[#3D5A80]" />
                  </div>
                  <h3 className="font-display text-xl font-medium text-[#1A2D45] mb-2">
                    {t('home', p.titleKey)}
                  </h3>
                  <div className="w-6 h-0.5 bg-[#8B6F9E]/50 mb-4 group-hover:w-10 transition-all duration-300" />
                  <p className="font-body text-xs text-[#3D5A80]/65 leading-loose tracking-wide font-light">
                    {t('home', p.textKey)}
                  </p>
                </motion.div>
              );
            })}
          </div>
        </div>
      </section>

      {/* ═══ CTA ═══ */}
      <section className="relative py-32 px-6 bg-[#3D5A80] overflow-hidden">
        {/* Geometric accent */}
        <div className="absolute top-0 right-0 w-64 h-64 opacity-10 pointer-events-none">
          <div className="w-full h-full bg-white" style={{clipPath: 'polygon(100% 0, 0 0, 100% 100%)'}} />
        </div>
        <div className="absolute bottom-0 left-0 w-48 h-48 opacity-10 pointer-events-none">
          <div className="w-full h-full bg-[#8B6F9E]" style={{clipPath: 'polygon(0 100%, 0 0, 100% 100%)'}} />
        </div>

        <div className="relative max-w-3xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
          >
            <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-white/50 mb-6">
              — Formación de Élite —
            </p>
            <h2 className="font-display font-light text-white mb-4 leading-tight"
                style={{ fontSize: 'clamp(2rem, 5vw, 3.5rem)' }}>
              {t('home', 'ctaTitle')}
            </h2>
            <div className="w-12 h-0.5 bg-[#8B6F9E] mx-auto mb-6" />
            <p className="font-body font-light text-white/60 text-sm leading-loose tracking-wide mb-10 max-w-lg mx-auto">
              {t('home', 'ctaText')}
            </p>
            <Link
              to="/contacto"
              className="inline-flex items-center gap-3 px-10 py-4 bg-white text-[#3D5A80] hover:bg-[#F2F2F5] font-body text-xs font-semibold tracking-widest uppercase transition-all duration-300"
            >
              {t('home', 'ctaButton')}
              <ArrowRight className="w-4 h-4" />
            </Link>
          </motion.div>
        </div>
      </section>

    </div>
  );
}