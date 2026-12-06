import React from 'react';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';
import { CheckCircle2 } from 'lucide-react';

const certifications = [
  {
    title: { es: 'Certificado PHI Level I — Fundamentos', en: 'PHI Level I Certificate — Foundations' },
    desc: { es: 'Acreditación en técnicas fundamentales de medicina estética.', en: 'Accreditation in fundamental aesthetic medicine techniques.' },
    requirements: {
      es: ['Título médico acreditado', 'Completar módulos teóricos', 'Examen práctico supervisado'],
      en: ['Accredited medical degree', 'Complete theoretical modules', 'Supervised practical exam'],
    },
    benefits: {
      es: ['Reconocimiento europeo', 'Acceso a comunidad PHI', 'Material didáctico exclusivo'],
      en: ['European recognition', 'PHI community access', 'Exclusive learning materials'],
    },
    tier: 'I',
  },
  {
    title: { es: 'Certificado PHI Level II — Avanzado', en: 'PHI Level II Certificate — Advanced' },
    desc: { es: 'Dominio de técnicas avanzadas y protocolos complejos.', en: 'Mastery of advanced techniques and complex protocols.' },
    requirements: {
      es: ['PHI Level I completado', 'Mínimo 50 procedimientos documentados', 'Evaluación de competencias'],
      en: ['PHI Level I completed', 'Minimum 50 documented procedures', 'Competency assessment'],
    },
    benefits: {
      es: ['Listado en directorio PHI', 'Acceso a masterclasses exclusivas', 'Mentoría personalizada'],
      en: ['Listed in PHI directory', 'Access to exclusive masterclasses', 'Personalized mentorship'],
    },
    tier: 'II',
  },
  {
    title: { es: 'Certificado PHI Master — Expert', en: 'PHI Master Certificate — Expert' },
    desc: { es: 'Máximo nivel de acreditación para líderes en medicina estética.', en: 'Highest level of accreditation for leaders in aesthetic medicine.' },
    requirements: {
      es: ['PHI Level II completado', 'Contribución científica publicada', 'Defensa ante tribunal experto'],
      en: ['PHI Level II completed', 'Published scientific contribution', 'Defense before expert panel'],
    },
    benefits: {
      es: ['Reconocimiento internacional', 'Invitación como formador PHI', 'Publicación de casos clínicos'],
      en: ['International recognition', 'Invitation as PHI trainer', 'Clinical case publication'],
    },
    tier: 'M',
  },
];

export default function Certifications() {
  const { t, lang } = useLang();

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Credentials —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('certifications', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('certifications', 'subtitle')}
          </p>
        </div>
      </div>

      {/* Cards */}
      <div className="max-w-4xl mx-auto px-6 py-20 space-y-6">
        {certifications.map((cert, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.4, delay: i * 0.1 }}
            className="bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 hover:shadow-lg transition-all duration-300 overflow-hidden"
          >
            <div className="h-0.5 bg-[#3D5A80]" />
            <div className="p-8 sm:p-10">
              <div className="flex flex-col sm:flex-row sm:items-start gap-5 mb-8">
                <div className="w-12 h-12 bg-gradient-to-br from-[#3D5A80] to-[#8B6F9E] flex items-center justify-center shrink-0">
                  <span className="font-display text-base font-light text-white">{cert.tier}</span>
                </div>
                <div>
                  <h3 className="font-display text-2xl font-medium text-[#1A2D45] mb-1">{cert.title[lang]}</h3>
                  <p className="font-body text-xs text-[#3D5A80]/60 font-light tracking-wide">{cert.desc[lang]}</p>
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-8">
                <div>
                  <p className="font-body text-xs font-bold tracking-widest uppercase text-[#3D5A80] mb-4">
                    {t('certifications', 'requirements')}
                  </p>
                  <ul className="space-y-2.5">
                    {cert.requirements[lang].map((req, j) => (
                      <li key={j} className="flex items-start gap-2.5 font-body text-sm text-[#3D5A80]/70 font-light">
                        <CheckCircle2 className="w-4 h-4 text-[#3D5A80] shrink-0 mt-0.5" />
                        {req}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-body text-xs font-bold tracking-widest uppercase text-[#3D5A80] mb-4">
                    {t('certifications', 'benefits')}
                  </p>
                  <ul className="space-y-2.5">
                    {cert.benefits[lang].map((ben, j) => (
                      <li key={j} className="flex items-start gap-2.5 font-body text-sm text-[#3D5A80]/70 font-light">
                        <CheckCircle2 className="w-4 h-4 text-[#8B6F9E] shrink-0 mt-0.5" />
                        {ben}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
}