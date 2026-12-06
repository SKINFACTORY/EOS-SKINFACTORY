import React, { useState } from 'react';
import { useLang } from '@/lib/LanguageContext';
import { motion, AnimatePresence } from 'framer-motion';
import { ArrowRight, Clock } from 'lucide-react';

const categories = {
  all: { es: 'Todo', en: 'All' },
  science: { es: 'Ciencia', en: 'Science' },
  techniques: { es: 'Técnicas', en: 'Techniques' },
  trends: { es: 'Tendencias', en: 'Trends' },
  safety: { es: 'Seguridad', en: 'Safety' },
  cases: { es: 'Casos Clínicos', en: 'Clinical Cases' },
};

const posts = [
  {
    title: { es: 'Avances en Bioestimuladores de Colágeno', en: 'Advances in Collagen Biostimulators' },
    excerpt: { es: 'Un análisis exhaustivo de los últimos desarrollos en bioestimuladores y su impacto en los protocolos de rejuvenecimiento facial.', en: 'A comprehensive analysis of the latest developments in biostimulators and their impact on facial rejuvenation protocols.' },
    category: 'science',
    date: { es: '28 Abr 2026', en: 'Apr 28, 2026' },
    readTime: 8,
  },
  {
    title: { es: 'Técnica de Microcánula: Guía Completa', en: 'Microcannula Technique: Complete Guide' },
    excerpt: { es: 'Todo lo que necesitas saber sobre la técnica de microcánula para inyección de ácido hialurónico con máxima seguridad.', en: 'Everything you need to know about the microcannula technique for hyaluronic acid injection with maximum safety.' },
    category: 'techniques',
    date: { es: '15 Abr 2026', en: 'Apr 15, 2026' },
    readTime: 12,
  },
  {
    title: { es: 'Tendencias 2026 en Medicina Estética', en: '2026 Trends in Aesthetic Medicine' },
    excerpt: { es: 'Las principales tendencias que están definiendo el futuro de la medicina estética en Europa.', en: 'The main trends shaping the future of aesthetic medicine in Europe.' },
    category: 'trends',
    date: { es: '2 Abr 2026', en: 'Apr 2, 2026' },
    readTime: 6,
  },
  {
    title: { es: 'Seguridad en Inyecciones Faciales: Protocolos Actualizados', en: 'Safety in Facial Injections: Updated Protocols' },
    excerpt: { es: 'Revisión de los protocolos de seguridad más recientes para minimizar complicaciones en procedimientos estéticos faciales.', en: 'Review of the latest safety protocols to minimize complications in facial aesthetic procedures.' },
    category: 'safety',
    date: { es: '20 Mar 2026', en: 'Mar 20, 2026' },
    readTime: 10,
  },
  {
    title: { es: 'Caso Clínico: Rejuvenecimiento Periocular', en: 'Clinical Case: Periocular Rejuvenation' },
    excerpt: { es: 'Presentación detallada de un caso de rejuvenecimiento de la zona periocular utilizando un enfoque combinado.', en: 'Detailed presentation of a periocular area rejuvenation case using a combined approach.' },
    category: 'cases',
    date: { es: '8 Mar 2026', en: 'Mar 8, 2026' },
    readTime: 15,
  },
  {
    title: { es: 'Anatomía Vascular Facial: Zonas de Riesgo', en: 'Facial Vascular Anatomy: Risk Zones' },
    excerpt: { es: 'Mapa detallado de las zonas de riesgo vascular para procedimientos de inyección facial.', en: 'Detailed map of vascular risk zones for facial injection procedures.' },
    category: 'safety',
    date: { es: '25 Feb 2026', en: 'Feb 25, 2026' },
    readTime: 9,
  },
];

const catColors = {
  science: 'bg-blue-50 border-blue-200 text-blue-600',
  techniques: 'bg-emerald-50 border-emerald-200 text-emerald-600',
  trends: 'bg-violet-50 border-violet-200 text-violet-600',
  safety: 'bg-red-50 border-red-200 text-red-600',
  cases: 'bg-amber-50 border-amber-200 text-amber-600',
};

export default function Blog() {
  const { t, lang } = useLang();
  const [activeCategory, setActiveCategory] = useState('all');

  const filtered = activeCategory === 'all' ? posts : posts.filter(p => p.category === activeCategory);

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Insights —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('blog', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('blog', 'subtitle')}
          </p>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-20">
        {/* Filters */}
        <div className="flex flex-wrap gap-2 mb-12">
          {Object.entries(categories).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setActiveCategory(key)}
              className={`px-4 py-2 font-body text-xs font-semibold tracking-widest uppercase transition-all duration-200 ${
                activeCategory === key
                  ? 'bg-[#3D5A80] text-white'
                  : 'bg-white border border-[#E0E0E8] text-[#3D5A80]/60 hover:border-[#3D5A80]/40 hover:text-[#3D5A80]'
              }`}
            >
              {label[lang]}
            </button>
          ))}
        </div>

        {/* Posts Grid */}
        <motion.div layout className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          <AnimatePresence mode="popLayout">
            {filtered.map((post) => (
              <motion.article
                key={post.title.es}
                layout
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.98 }}
                transition={{ duration: 0.25 }}
                className="group bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 hover:shadow-lg hover:-translate-y-0.5 transition-all duration-300 overflow-hidden"
              >
                <div className="h-0.5 bg-[#3D5A80]" />
                <div className="p-7">
                  <div className="flex items-center justify-between mb-5">
                    <span className={`px-2.5 py-0.5 border text-xs font-body font-semibold rounded-sm ${catColors[post.category]}`}>
                      {categories[post.category][lang]}
                    </span>
                    <span className="flex items-center gap-1 font-body text-xs text-[#3D5A80]/45">
                      <Clock className="w-3 h-3" />
                      {post.readTime} {t('blog', 'minRead')}
                    </span>
                  </div>

                  <h3 className="font-display text-lg font-medium text-[#1A2D45] mb-2 line-clamp-2 group-hover:text-[#3D5A80] transition-colors">
                    {post.title[lang]}
                  </h3>
                  <div className="w-6 h-0.5 bg-[#8B6F9E]/40 mb-3 group-hover:w-10 transition-all duration-300" />
                  <p className="font-body text-xs text-[#3D5A80]/55 leading-loose font-light tracking-wide mb-5 line-clamp-3">
                    {post.excerpt[lang]}
                  </p>

                  <div className="flex items-center justify-between pt-4 border-t border-[#E8E8EF]">
                    <span className="font-body text-xs text-[#3D5A80]/40">{post.date[lang]}</span>
                    <span className="flex items-center gap-1.5 font-body text-xs font-semibold text-[#3D5A80] cursor-pointer tracking-wide group-hover:gap-2 transition-all">
                      {t('blog', 'readMore')}
                      <ArrowRight className="w-3.5 h-3.5" />
                    </span>
                  </div>
                </div>
              </motion.article>
            ))}
          </AnimatePresence>
        </motion.div>
      </div>
    </div>
  );
}