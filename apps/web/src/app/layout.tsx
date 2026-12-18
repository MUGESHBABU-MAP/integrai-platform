import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';

import './globals.css';

export const metadata: Metadata = {
  title: 'IntegrAI — Enterprise incident intelligence',
  description:
    'IntegrAI is an enterprise technical incident intelligence platform in development. The incident workspace and live model-provider status are available; real AI inference is not enabled by default.',
  applicationName: 'IntegrAI',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#071019',
};

type RootLayoutProps = Readonly<{
  children: ReactNode;
}>;

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
