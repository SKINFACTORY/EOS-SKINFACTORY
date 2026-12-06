import React from 'react';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';
import { BookOpen, Eye, Hand, Award } from 'lucide-react';

const steps = [
  { titleKey: 'step1Title', textKey: 'step1Text', icon: BookOpen, num: '01' },
  { titleKey: 'step2Title', textKey: 'step2Text', icon: Eye, num: '02' },
  { titleKey: 'step3Title', textKey: 'step3Text', icon: Hand, num: '03' },
  { titleKey: 'step4Title', textKey: 'step4Text', icon: Award, num: '04' },
];

export default function Methodology() {
  const { t } = useLang();

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Method —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('methodology', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('methodology', 'subtitle')}
          </p>
        </div>
      </div>

      {/* Steps */}
      <div className="max-w-4xl mx-auto px-6 py-20">
        <div className="space-y-0">
          {steps.map((step, i) => {
            const Icon = step.icon;
            const isLast = i === steps.length - 1;
            return (
              <div key={i} className="relative flex gap-8">
                <div className="flex flex-col items-center shrink-0">
                  <motion.div
                    initial={{ opacity: 0, scale: 0.8 }}
                    whileInView={{ opacity: 1, scale: 1 }}
                    viewport={{ once: true }}
                    transition={{ duration: 0.4, delay: i * 0.1 }}
                    className="relative z-10 w-12 h-12 bg-white border border-[#3D5A80]/30 flex items-center justify-center"
                  >
                    <Icon className="w-4 h-4 text-[#3D5A80]" />
                  </motion.div>
                  {!isLast && (
                    <div className="flex-1 w-px bg-[#3D5A80]/15 min-h-[70px]" />
                  )}
                </div>

                <motion.div
                  initial={{ opacity: 0, x: 15 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.5, delay: i * 0.1 }}
                  className={`pb-12 ${isLast ? 'pb-0' : ''}`}
                >
                  <div className="font-display text-5xl font-light text-[#3D5A80]/8 leading-none mb-1 select-none">
                    {step.num}
                  </div>
                  <h3 className="font-display text-2xl font-medium text-[#1A2D45] mb-2">
                    {t('methodology', step.titleKey)}
                  </h3>
                  <div className="w-8 h-0.5 bg-[#8B6F9E] mb-4" />
                  <p className="font-body text-sm text-[#3D5A80]/65 leading-loose font-light tracking-wide max-w-xl">
                    {t('methodology', step.textKey)}
                  </p>
                </motion.div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Philosophy */}
      <section className="bg-[#3D5A80] py-24 px-6">
        <div className="max-w-3xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
          >
            <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-white/50 mb-6">— Filosofía —</p>
            <h2 className="font-display font-light text-white mb-5" style={{ fontSize: 'clamp(2rem, 4vw, 3rem)' }}>
              {t('methodology', 'philosophyTitle')}
            </h2>
            <div className="w-12 h-0.5 bg-[#8B6F9E] mx-auto mb-8" />
            <p className="font-display italic text-white/60 text-xl leading-loose">
              "{t('methodology', 'philosophyText')}"
            </p>
          </motion.div>
        </div>
      </section>
    </div>
  );
}