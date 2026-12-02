// ATLAS local icon renderer.
// Replaces Phosphor <i class="ph ph-name"> placeholders with inline SVGs.
// This keeps icons working even when the external icon CDN fails or is blocked.

const NS = 'http://www.w3.org/2000/svg';

const ICONS = {
  'house': '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10.5V20h5v-5h4v5h5v-9.5"/>',
  'bell': '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
  'envelope-simple': '<path d="M4 6h16v12H4z"/><path d="m4 7 8 6 8-6"/>',
  'envelope-open': '<path d="M4 10v8h16v-8l-8-6-8 6z"/><path d="m4 11 8 5 8-5"/>',
  'check-square': '<path d="M4 4h16v16H4z"/><path d="m8 12 3 3 5-6"/>',
  'users': '<path d="M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  'squares-four': '<path d="M4 4h6v6H4z"/><path d="M14 4h6v6h-6z"/><path d="M4 14h6v6H4z"/><path d="M14 14h6v6h-6z"/>',
  'trophy': '<path d="M8 21h8"/><path d="M12 17v4"/><path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4a3 3 0 0 0 3 3"/><path d="M17 6h3a3 3 0 0 1-3 3"/>',
  'heartbeat': '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z"/><path d="M3.5 12h4l1.5-3 3 6 2-4h6.5"/>',
  'lifebuoy': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m4.9 4.9 4.3 4.3"/><path d="m14.8 14.8 4.3 4.3"/><path d="m19.1 4.9-4.3 4.3"/><path d="m9.2 14.8-4.3 4.3"/>',
  'calendar': '<path d="M4 5h16v15H4z"/><path d="M8 3v4"/><path d="M16 3v4"/><path d="M4 9h16"/>',
  'newspaper': '<path d="M4 5h13v14H4z"/><path d="M17 8h3v9a2 2 0 0 1-2 2h-1"/><path d="M7 9h7"/><path d="M7 13h7"/><path d="M7 17h4"/>',
  'clipboard-text': '<path d="M8 4h8v4H8z"/><path d="M16 6h2a2 2 0 0 1 2 2v11H4V8a2 2 0 0 1 2-2h2"/><path d="M8 12h8"/><path d="M8 16h6"/>',
  'calendar-check': '<path d="M4 5h16v15H4z"/><path d="M8 3v4"/><path d="M16 3v4"/><path d="M4 9h16"/><path d="m8 15 2 2 5-5"/>',
  'flask': '<path d="M9 3h6"/><path d="M10 3v6l-5.5 9A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-3L14 9V3"/><path d="M7 16h10"/>',
  'megaphone': '<path d="M3 11v3a2 2 0 0 0 2 2h2l5 4v-6l8 2V7l-8 2V3L7 7H5a2 2 0 0 0-2 2v2z"/>',
  'briefcase': '<path d="M10 6V4h4v2"/><path d="M3 7h18v12H3z"/><path d="M3 12h18"/>',
  'user-gear': '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 12-4.9"/><circle cx="18" cy="17" r="3"/><path d="M18 12v2"/><path d="M18 20v2"/><path d="M13 17h2"/><path d="M21 17h2"/>',
  'chart-line': '<path d="M4 19h16"/><path d="M4 19V5"/><path d="m6 15 4-4 3 3 6-7"/>',
  'currency-dollar': '<path d="M12 3v18"/><path d="M17 7a4 4 0 0 0-5-2c-2 0-4 1-4 3s2 3 4 3 5 1 5 4-3 4-5 4a6 6 0 0 1-5-2"/>',
  'gear-six': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6V21h-4v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.6-1H3v-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1L7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.6V3h4v.1a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.1v4h-.1a1.7 1.7 0 0 0-1.6 1z"/>',
  'question': '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4.2 1.8c-1.2 1-1.7 1.5-1.7 3.2"/><path d="M12 17h.01"/>',
  'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7h.01"/>',
  'sign-out': '<path d="M10 17l5-5-5-5"/><path d="M15 12H3"/><path d="M14 4h5v16h-5"/>',
  'book-open-text': '<path d="M4 5a3 3 0 0 1 3-2h13v16H7a3 3 0 0 0-3 2z"/><path d="M8 8h8"/><path d="M8 12h8"/>',
  'book-open': '<path d="M4 5a3 3 0 0 1 3-2h13v16H7a3 3 0 0 0-3 2z"/><path d="M20 3v16"/>',
  'books': '<path d="M4 5h5v16H4z"/><path d="M9 5h5v16H9z"/><path d="M14 7l4-1 3 14-4 1z"/>',
  'caret-down': '<path d="m6 9 6 6 6-6"/>',
  'caret-left': '<path d="m15 18-6-6 6-6"/>',
  'caret-right': '<path d="m9 18 6-6-6-6"/>',
  'eye': '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  'eye-slash': '<path d="M3 3l18 18"/><path d="M10.6 10.6a3 3 0 0 0 3.8 3.8"/><path d="M9.9 4.4A10.7 10.7 0 0 1 12 4c6 0 10 8 10 8a16.5 16.5 0 0 1-3.2 4.2"/><path d="M6.6 6.6A16.8 16.8 0 0 0 2 12s4 7 10 7a10.7 10.7 0 0 0 4.4-1"/>',
  'buildings': '<path d="M4 21V5h7v16"/><path d="M13 21V9h7v12"/><path d="M7 8h1"/><path d="M7 12h1"/><path d="M7 16h1"/><path d="M16 12h1"/><path d="M16 16h1"/>',
  'student': '<path d="m2 9 10-5 10 5-10 5z"/><path d="M6 11v5c3 3 9 3 12 0v-5"/><path d="M22 9v6"/>',
  'robot': '<rect x="5" y="7" width="14" height="12" rx="2"/><path d="M12 7V3"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><path d="M9 16h6"/>',
  'chart-bar': '<path d="M4 20h16"/><path d="M7 16V9"/><path d="M12 16V5"/><path d="M17 16v-6"/>',
  'check-circle': '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  'chats-circle': '<path d="M21 11.5a8.4 8.4 0 0 1-8.5 8.5 8.9 8.9 0 0 1-4-.9L3 21l1.9-5.2A8.5 8.5 0 1 1 21 11.5z"/><path d="M8 11h8"/><path d="M8 15h5"/>',
  'identification-badge': '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h6"/><circle cx="12" cy="12" r="2"/><path d="M8 18a4 4 0 0 1 8 0"/>',
  'user-circle': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="10" r="3"/><path d="M7 19a5 5 0 0 1 10 0"/>',
  'text-aa': '<path d="M4 18 8 6l4 12"/><path d="M5.5 14h5"/><path d="M14 18l3-8 3 8"/><path d="M15.3 15h3.4"/>',
  'circle-half': '<circle cx="12" cy="12" r="9"/><path d="M12 3v18"/>',
  'paint-bucket': '<path d="m3 14 8-8 7 7-8 8z"/><path d="M11 6 8 3"/><path d="M19 16s2 2 2 3a2 2 0 0 1-4 0c0-1 2-3 2-3z"/>',
  'text-underline': '<path d="M7 4v6a5 5 0 0 0 10 0V4"/><path d="M5 21h14"/>',
  'moon-stars': '<path d="M21 14.5A8 8 0 1 1 9.5 3a7 7 0 0 0 11.5 11.5z"/><path d="M17 3v4"/><path d="M15 5h4"/>',
  'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.9 4.9 1.4 1.4"/><path d="m17.7 17.7 1.4 1.4"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m4.9 19.1 1.4-1.4"/><path d="m17.7 6.3 1.4-1.4"/>',
  'download-simple': '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  'arrow-left': '<path d="M19 12H5"/><path d="m12 19-7-7 7-7"/>',
  'arrow-right': '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  'target': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  'database': '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  'image': '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8" cy="10" r="2"/><path d="m21 16-5-5L5 19"/>',
  'share-network': '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 10.6 6.8-4.2"/><path d="m8.6 13.4 6.8 4.2"/>',
  'lock-key': '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><path d="M12 15v2"/>',
  'user-circle-check': '<circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-5"/>',
  'wifi-high': '<path d="M2 9a15 15 0 0 1 20 0"/><path d="M5 12.5a10.5 10.5 0 0 1 14 0"/><path d="M8.5 16a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/>',
  'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  'cookie': '<path d="M21 12a9 9 0 1 1-9-9 4 4 0 0 0 4 4 4 4 0 0 0 5 5z"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="16" r="1"/><circle cx="16" cy="13" r="1"/>',
  'arrow-square-out': '<path d="M14 3h7v7"/><path d="M10 14 21 3"/><path d="M21 14v6H4V3h6"/>',
  'plus': '<path d="M12 5v14"/><path d="M5 12h14"/>',
  'ticket': '<path d="M4 7h16v4a2 2 0 0 0 0 4v4H4v-4a2 2 0 0 0 0-4z"/><path d="M9 9v6"/><path d="M15 9v6"/>',
  'receipt': '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6"/><path d="M9 12h6"/><path d="M9 16h4"/>',
  'shield-check': '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-5"/>',
  'warning-circle': '<circle cx="12" cy="12" r="9"/><path d="M12 7v6"/><path d="M12 17h.01"/>',
  'plugs-connected': '<path d="M7 7v5"/><path d="M11 7v5"/><path d="M5 12h8v2a4 4 0 0 1-8 0z"/><path d="M19 17v-5"/><path d="M15 17v-5"/><path d="M21 12h-8v-2a4 4 0 0 1 8 0z"/><path d="M12 14h1"/>',
  'trash': '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M6 6l1 15h10l1-15"/><path d="M10 11v6"/><path d="M14 11v6"/>',
  'push-pin': '<path d="M15 4 20 9l-4 1-5 5v4l-2 2-2-2h4l-5-5-1 4-5-5 8-8z"/>',
  'paperclip': '<path d="M21 12.5 12.5 21a6 6 0 0 1-8.5-8.5l9-9a4 4 0 0 1 5.7 5.7l-9 9a2 2 0 0 1-2.8-2.8l8.5-8.5"/>',
  'user-minus': '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M17 11h5"/>',
  'chalkboard-teacher': '<path d="M3 4h18v12H3z"/><path d="M8 20h8"/><path d="M12 16v4"/><circle cx="8" cy="9" r="2"/><path d="M12 12h6"/>',
  'magnifying-glass': '<circle cx="11" cy="11" r="7"/><path d="m16 16 5 5"/>',
  'x-circle': '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6"/><path d="m15 9-6 6"/>',
  'floppy-disk': '<path d="M5 3h12l2 2v16H5z"/><path d="M8 3v6h8"/><path d="M8 21v-7h8v7"/>',
  'cloud-arrow-up': '<path d="M17 18h1a4 4 0 0 0 0-8 6 6 0 0 0-11.5-2A5 5 0 0 0 6 18h1"/><path d="M12 18V9"/><path d="m8 13 4-4 4 4"/>',
  'paper-plane-tilt': '<path d="M3 11 21 3l-8 18-2-8z"/><path d="m11 13 10-10"/>',
  'phone': '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 2 .7 2.9a2 2 0 0 1-.4 2.1L8.1 10a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.9.6 2.9.7a2 2 0 0 1 1.6 1.9z"/>',
  'chart-line-up': '<path d="M4 19h16"/><path d="M4 19V5"/><path d="m6 15 4-4 3 3 6-7"/><path d="M15 7h4v4"/>',
  'trend-up': '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  'exam': '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="m9 12 1.5 1.5L13 11"/><path d="M9 17h6"/>',
  'file-text': '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 12h6"/><path d="M9 16h6"/>',
  'file-pdf': '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 17v-4h1.5a1.5 1.5 0 0 1 0 3H9"/>',
  'users-three': '<circle cx="12" cy="8" r="3"/><path d="M6.5 20a5.5 5.5 0 0 1 11 0"/><circle cx="5" cy="10" r="2"/><path d="M2 18a3.5 3.5 0 0 1 3.5-3"/><circle cx="19" cy="10" r="2"/><path d="M22 18a3.5 3.5 0 0 0-3.5-3"/>',
  'note-pencil': '<path d="M12 4H5v15h15v-7"/><path d="M18.5 2.5a2.1 2.1 0 0 1 3 3L13 14l-4 1 1-4z"/>',
  'wallet': '<path d="M4 6h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4z"/><path d="M4 6a2 2 0 0 1 2-2h10v2"/><path d="M15 13h2"/>',
  'shopping-cart': '<path d="M3 4h2l2.4 11h10.2L20 7H6.2"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>',
  'rocket-launch': '<path d="M12 15l-3-3a13 13 0 0 1 9-8.5 1 1 0 0 1 1.5 1.5A13 13 0 0 1 12 15z"/><path d="M9 12H5l2-4h4"/><path d="M12 15v4l4-2v-4"/><path d="M6 16c-1.5 1-2 3-2 4 1 0 3-.5 4-2"/>',
  'handshake': '<path d="m11 17 2 2a1.4 1.4 0 0 0 2-2"/><path d="m14 14 2.5 2.5a1.4 1.4 0 0 0 2-2L15 11"/><path d="M2 12l4-5 5 1 3-1 4 1 4 4"/><path d="M6 7l-1 9 3 3"/><path d="M11 8 8 11a1.4 1.4 0 0 0 2 2l2.5-2.5"/>',
  'stack': '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 12 9 5 9-5"/><path d="m3 16 9 5 9-5"/>',
  'puzzle-piece': '<path d="M5 7h3a2 2 0 1 1 4 0h3v3a2 2 0 1 1 0 4v3h-3a2 2 0 1 0-4 0H5v-3a2 2 0 1 0 0-4z"/>',
  'flag': '<path d="M5 21V4"/><path d="M5 4h12l-2 4 2 4H5"/>',
  'list-bullets': '<path d="M9 6h11"/><path d="M9 12h11"/><path d="M9 18h11"/><path d="M4.5 6h.01"/><path d="M4.5 12h.01"/><path d="M4.5 18h.01"/>',
  'cpu': '<path d="M7 7h10v10H7z"/><path d="M10 10h4v4h-4z"/><path d="M10 3v4"/><path d="M14 3v4"/><path d="M10 17v4"/><path d="M14 17v4"/><path d="M3 10h4"/><path d="M3 14h4"/><path d="M17 10h4"/><path d="M17 14h4"/>',
  'qr-code': '<path d="M4 4h6v6H4z"/><path d="M14 4h6v6h-6z"/><path d="M4 14h6v6H4z"/><path d="M14 14h2v2h-2z"/><path d="M18 18h2v2h-2z"/><path d="M14 20h2"/><path d="M20 14v2"/>',
  'headset': '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><path d="M4 14h3v5H5a1 1 0 0 1-1-1z"/><path d="M20 14h-3v5h2a1 1 0 0 0 1-1z"/><path d="M17 19a3 3 0 0 1-3 2h-2"/>',
  'chalkboard': '<path d="M3 4h18v12H3z"/><path d="M14 20l-2-4-2 4"/><path d="M7 8h6"/><path d="M7 12h4"/>',
  'graduation-cap': '<path d="m2 9 10-5 10 5-10 5z"/><path d="M6 11v5c3 2.5 9 2.5 12 0v-5"/><path d="M22 9v6"/>',
  'link': '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  'chat-circle': '<path d="M21 12a9 9 0 0 1-13.5 7.8L3 21l1.2-4.5A9 9 0 1 1 21 12z"/>',
  'globe': '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>',
  'notebook': '<path d="M6 3h13v18H6z"/><path d="M9 3v18"/><path d="M12 8h4"/><path d="M12 12h4"/><path d="M4 7h3"/><path d="M4 12h3"/><path d="M4 17h3"/>',
  'pencil-ruler': '<path d="M15 4l5 5L9 20H4v-5z"/><path d="m12 7 5 5"/><path d="M4 4h4v6"/><path d="M4 7h2"/>',
  'storefront': '<path d="M4 10v10h16V10"/><path d="M3 10 5 4h14l2 6z"/><path d="M3 10a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/><path d="M10 20v-5h4v5"/>',
  'translate': '<path d="M3 5h10"/><path d="M8 3v2"/><path d="M5 5c1 4 4 7 7 8"/><path d="M11 5c-1 4-3 7-7 9"/><path d="m13 21 4-9 4 9"/><path d="M14.5 18h5"/>',
  'instagram-logo': '<path d="M4 8a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z"/><circle cx="12" cy="12" r="3.5"/><path d="M17 7h.01"/>',
  'facebook-logo': '<circle cx="12" cy="12" r="9"/><path d="M15 8h-1.5A2.5 2.5 0 0 0 11 10.5V21"/><path d="M8.5 13h6"/>',
  'whatsapp-logo': '<path d="M3 21l1.5-4.5A9 9 0 1 1 8 20z"/><path d="M9 9c0 3.5 2.5 6 6 6l1-1.5-2-1-1 1c-1-.5-2-1.5-2.5-2.5l1-1-1-2z"/>',
  'tiktok-logo': '<path d="M14 3v12a4 4 0 1 1-4-4"/><path d="M14 3a5 5 0 0 0 5 5"/>',
};

const FALLBACK = '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/><path d="M12 8v8"/>';

function getIconName(el) {
  for (const cls of Array.from(el.classList || [])) {
    if (cls.startsWith('ph-')) return cls.slice(3);
  }
  return '';
}

function renderIconElement(el) {
  if (!el || el.dataset.atlasIconRendered === '1') return;
  const name = getIconName(el);
  if (!name) return;

  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', el.getAttribute('aria-hidden') || 'true');
  svg.setAttribute('focusable', 'false');
  svg.classList.add('atlas-svg-icon', 'ph', `ph-${name}`);

  const style = el.getAttribute('style');
  if (style) svg.setAttribute('style', style);

  const title = el.getAttribute('title');
  if (title) svg.setAttribute('title', title);

  svg.innerHTML = ICONS[name] || FALLBACK;
  el.dataset.atlasIconRendered = '1';
  el.replaceWith(svg);
}

function renderIcons(root = document) {
  const nodes = root instanceof Element && root.matches('i.ph[class*="ph-"]')
    ? [root]
    : Array.from(root.querySelectorAll?.('i.ph[class*="ph-"]') || []);
  nodes.forEach(renderIconElement);
}

function startIconObserver() {
  renderIcons(document);
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      for (const node of mutation.addedNodes) {
        if (node.nodeType !== 1) continue;
        renderIcons(node);
      }
    }
  });
  observer.observe(document.documentElement, { childList: true, subtree: true });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', startIconObserver, { once: true });
} else {
  startIconObserver();
}

window.AtlasIcons = {
  render: renderIcons,
};
