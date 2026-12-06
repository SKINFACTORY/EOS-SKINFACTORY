import React, { useState } from 'react';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Mail, Phone, MapPin, Clock, Send } from 'lucide-react';
import { toast } from 'sonner';

export default function Contact() {
  const { t } = useLang();
  const [sending, setSending] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const form = e.target;
    setSending(true);
    try {
      const data = Object.fromEntries(new FormData(form).entries());
      const res = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      if (!res.ok) throw new Error(String(res.status));
      toast.success('Mensaje enviado correctamente');
      form.reset();
    } catch {
      toast.error('No se pudo enviar el mensaje. Escríbanos a info@phiaestheticpharma.eu');
    } finally {
      setSending(false);
    }
  };

  const contactInfo = [
    { icon: Mail, label: t('contact', 'email'), value: 'info@phiaestheticpharma.eu' },
    { icon: Phone, label: t('contact', 'phone'), value: '+34 722 243 008' },
    { icon: MapPin, label: t('contact', 'address'), value: 'Jaime Beltrán 1, 46007 Valencia, Spain' },
    { icon: Clock, label: t('contact', 'schedule'), value: t('contact', 'scheduleText') },
  ];

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Contact —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('contact', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('contact', 'subtitle')}
          </p>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-20">
        <div className="grid lg:grid-cols-5 gap-10">

          {/* Form */}
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5 }}
            className="lg:col-span-3"
          >
            <form onSubmit={handleSubmit} className="bg-white border border-[#E0E0E8] p-8 sm:p-10 space-y-5">
              <input type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" style={{ position: "absolute", left: "-9999px" }} />
              <div className="grid sm:grid-cols-2 gap-5">
                <div className="space-y-1.5">
                  <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">{t('contact', 'name')}</Label>
                  <Input name="name" required placeholder="Dr. / Dra." className="font-body h-11 border-[#E0E0E8] focus-visible:ring-[#3D5A80] focus-visible:ring-1 rounded-none" />
                </div>
                <div className="space-y-1.5">
                  <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">{t('contact', 'email')}</Label>
                  <Input name="email" required type="email" placeholder="email@example.com" className="font-body h-11 border-[#E0E0E8] focus-visible:ring-[#3D5A80] focus-visible:ring-1 rounded-none" />
                </div>
              </div>
              <div className="grid sm:grid-cols-2 gap-5">
                <div className="space-y-1.5">
                  <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">{t('contact', 'phone')}</Label>
                  <Input name="phone" placeholder="+34 600 000 000" className="font-body h-11 border-[#E0E0E8] focus-visible:ring-[#3D5A80] focus-visible:ring-1 rounded-none" />
                </div>
                <div className="space-y-1.5">
                  <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">{t('contact', 'subject')}</Label>
                  <Input name="subject" required className="font-body h-11 border-[#E0E0E8] focus-visible:ring-[#3D5A80] focus-visible:ring-1 rounded-none" />
                </div>
              </div>
              <div className="space-y-1.5">
                <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">
                  {t('contact', 'collegiate')} <span className="text-[#8B6F9E]">*</span>
                </Label>
                <Input name="collegiate"
                  required
                  placeholder={t('contact', 'collegiatePlaceholder')}
                  className="font-body h-11 border-[#8B6F9E]/40 bg-[#8B6F9E]/5 focus-visible:ring-[#8B6F9E] focus-visible:ring-1 rounded-none"
                />
                <p className="font-body text-xs text-[#8B6F9E]/70 italic">{t('contact', 'collegiateNote')}</p>
              </div>
              <div className="space-y-1.5">
                <Label className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/60">{t('contact', 'message')}</Label>
                <Textarea name="message" required rows={5} className="font-body border-[#E0E0E8] resize-none focus-visible:ring-[#3D5A80] focus-visible:ring-1 rounded-none" />
              </div>
              <button
                type="submit"
                disabled={sending}
                className="inline-flex items-center gap-3 px-8 py-3.5 bg-[#3D5A80] hover:bg-[#2d4a70] disabled:opacity-60 text-white font-body text-xs font-semibold tracking-widest uppercase transition-all duration-300"
              >
                {sending
                  ? <div className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  : <Send className="w-3.5 h-3.5" />
                }
                {t('contact', 'send')}
              </button>
            </form>
          </motion.div>

          {/* Info */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5 }}
            className="lg:col-span-2 space-y-3"
          >
            {contactInfo.map((item, i) => {
              const Icon = item.icon;
              return (
                <div key={i} className="flex items-start gap-4 p-5 bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 transition-colors">
                  <div className="w-9 h-9 bg-[#3D5A80]/8 border border-[#3D5A80]/15 flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4 text-[#3D5A80]" />
                  </div>
                  <div>
                    <p className="font-body text-xs tracking-widest uppercase text-[#3D5A80]/50 mb-0.5">{item.label}</p>
                    <p className="font-body text-sm text-[#1A2D45] font-light tracking-wide">{item.value}</p>
                  </div>
                </div>
              );
            })}
          </motion.div>
        </div>
      </div>
    </div>
  );
}