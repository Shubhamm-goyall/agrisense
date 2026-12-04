// Farmer-facing wording for Soil Health Card results (English / Punjabi / Hindi).
export const NUT = {
  N: { en: 'Nitrogen', pa: 'ਨਾਈਟ੍ਰੋਜਨ', hi: 'नाइट्रोजन' },
  P: { en: 'Phosphorus', pa: 'ਫ਼ਾਸਫ਼ੋਰਸ', hi: 'फ़ॉस्फ़ोरस' },
  K: { en: 'Potash (K)', pa: 'ਪੋਟਾਸ਼', hi: 'पोटाश' },
  OC: { en: 'Organic carbon', pa: 'ਜੈਵਿਕ ਕਾਰਬਨ', hi: 'जैविक कार्बन' },
  pH: { en: 'Soil pH', pa: 'ਮਿੱਟੀ ਦਾ pH', hi: 'मिट्टी का pH' },
  EC: { en: 'Salinity', pa: 'ਲੂਣਾਪਣ', hi: 'लवणता' },
  S: { en: 'Sulphur', pa: 'ਗੰਧਕ', hi: 'गंधक' },
  Zn: { en: 'Zinc', pa: 'ਜ਼ਿੰਕ', hi: 'जिंक' },
  Fe: { en: 'Iron', pa: 'ਲੋਹਾ', hi: 'लोहा' },
  Mn: { en: 'Manganese', pa: 'ਮੈਂਗਨੀਜ਼', hi: 'मैंगनीज़' },
  Cu: { en: 'Copper', pa: 'ਤਾਂਬਾ', hi: 'तांबा' },
  B: { en: 'Boron', pa: 'ਬੋਰਾਨ', hi: 'बोरॉन' },
}

const WORD = {
  low: { en: 'low', pa: 'ਘੱਟ', hi: 'कम' },
  short: { en: 'short', pa: 'ਘਾਟ', hi: 'कमी' },
  pH: { en: 'alkaline or acidic', pa: 'ਖਾਰੀ ਜਾਂ ਤੇਜ਼ਾਬੀ', hi: 'क्षारीय या अम्लीय' },
  EC: { en: 'salty', pa: 'ਲੂਣੀ', hi: 'लवणीय' },
}
const wordFor = (key) => (['N', 'P', 'K', 'OC'].includes(key) ? 'low' : key === 'pH' ? 'pH' : key === 'EC' ? 'EC' : 'short')

export const ADVICE = {
  N: { en: 'Give urea in split doses as PAU recommends — not all at once.', pa: 'ਯੂਰੀਆ PAU ਦੀ ਸਿਫ਼ਾਰਸ਼ ਅਨੁਸਾਰ ਕਿਸ਼ਤਾਂ ਵਿੱਚ ਪਾਓ — ਇੱਕੋ ਵਾਰ ਨਹੀਂ।', hi: 'यूरिया PAU की सिफ़ारिश के अनुसार किस्तों में डालें — एक साथ नहीं।' },
  P: { en: 'Ask about phosphorus (DAP or single super phosphate) at sowing.', pa: 'ਬਿਜਾਈ ਵੇਲੇ ਫ਼ਾਸਫ਼ੋਰਸ (DAP ਜਾਂ ਸਿੰਗਲ ਸੁਪਰ ਫ਼ਾਸਫ਼ੇਟ) ਬਾਰੇ ਪੁੱਛੋ।', hi: 'बुवाई के समय फ़ॉस्फ़ोरस (DAP या सिंगल सुपर फ़ॉस्फ़ेट) के बारे में पूछें।' },
  K: { en: 'Ask about potash (muriate of potash) — apply only if your own card shows it low.', pa: 'ਪੋਟਾਸ਼ (ਮਿਊਰੇਟ ਆਫ਼ ਪੋਟਾਸ਼) ਬਾਰੇ ਪੁੱਛੋ — ਤਾਂ ਹੀ ਪਾਓ ਜੇ ਤੁਹਾਡੇ ਕਾਰਡ ਵਿੱਚ ਘੱਟ ਹੋਵੇ।', hi: 'पोटाश (म्यूरेट ऑफ़ पोटाश) के बारे में पूछें — तभी डालें जब आपके कार्ड में कम हो।' },
  OC: { en: 'Add farmyard or green manure and mix crop straw into the soil — don\'t burn it.', pa: 'ਰੂੜੀ ਜਾਂ ਹਰੀ ਖਾਦ ਪਾਓ ਅਤੇ ਪਰਾਲੀ ਮਿੱਟੀ ਵਿੱਚ ਮਿਲਾਓ — ਸਾੜੋ ਨਾ।', hi: 'गोबर या हरी खाद डालें और पराली मिट्टी में मिलाएँ — जलाएँ नहीं।' },
  pH: { en: 'Some soils here are alkaline — gypsum and good drainage help; ask your KVK.', pa: 'ਇੱਥੇ ਕੁਝ ਮਿੱਟੀ ਖਾਰੀ ਹੈ — ਜਿਪਸਮ ਅਤੇ ਪਾਣੀ ਦਾ ਚੰਗਾ ਨਿਕਾਸ ਮਦਦ ਕਰਦਾ ਹੈ; KVK ਨੂੰ ਪੁੱਛੋ।', hi: 'यहाँ कुछ मिट्टी क्षारीय है — जिप्सम और पानी की अच्छी निकासी मदद करती है; KVK से पूछें।' },
  EC: { en: 'Some soils here are salty — get your irrigation water tested and ask your KVK.', pa: 'ਇੱਥੇ ਕੁਝ ਮਿੱਟੀ ਲੂਣੀ ਹੈ — ਸਿੰਚਾਈ ਦੇ ਪਾਣੀ ਦੀ ਜਾਂਚ ਕਰਾਓ ਅਤੇ KVK ਨੂੰ ਪੁੱਛੋ।', hi: 'यहाँ कुछ मिट्टी लवणीय है — सिंचाई के पानी की जाँच कराएँ और KVK से पूछें।' },
  S: { en: 'Sulphur may be short — gypsum or single super phosphate supply it.', pa: 'ਗੰਧਕ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — ਜਿਪਸਮ ਜਾਂ ਸਿੰਗਲ ਸੁਪਰ ਫ਼ਾਸਫ਼ੇਟ ਨਾਲ ਪੂਰੀ ਹੁੰਦੀ ਹੈ।', hi: 'गंधक की कमी हो सकती है — जिप्सम या सिंगल सुपर फ़ॉस्फ़ेट से पूरी होती है।' },
  Zn: { en: 'Zinc may be short — ask about zinc sulphate, especially for paddy.', pa: 'ਜ਼ਿੰਕ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — ਖ਼ਾਸ ਕਰਕੇ ਝੋਨੇ ਲਈ ਜ਼ਿੰਕ ਸਲਫ਼ੇਟ ਬਾਰੇ ਪੁੱਛੋ।', hi: 'जिंक की कमी हो सकती है — ख़ासकर धान के लिए जिंक सल्फ़ेट के बारे में पूछें।' },
  Fe: { en: 'Iron may be short — young paddy can turn yellow; ask about a ferrous sulphate spray.', pa: 'ਲੋਹੇ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — ਨਵਾਂ ਝੋਨਾ ਪੀਲਾ ਪੈ ਸਕਦਾ ਹੈ; ਫ਼ੈਰਸ ਸਲਫ਼ੇਟ ਛਿੜਕਾਅ ਬਾਰੇ ਪੁੱਛੋ।', hi: 'लोहे की कमी हो सकती है — नया धान पीला पड़ सकता है; फ़ेरस सल्फ़ेट छिड़काव के बारे में पूछें।' },
  Mn: { en: 'Manganese may be short — common in wheat after paddy on light soils; ask about a manganese sulphate spray.', pa: 'ਮੈਂਗਨੀਜ਼ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — ਹਲਕੀਆਂ ਜ਼ਮੀਨਾਂ ਵਿੱਚ ਝੋਨੇ ਪਿੱਛੋਂ ਕਣਕ ਵਿੱਚ ਆਮ; ਮੈਂਗਨੀਜ਼ ਸਲਫ਼ੇਟ ਛਿੜਕਾਅ ਬਾਰੇ ਪੁੱਛੋ।', hi: 'मैंगनीज़ की कमी हो सकती है — हल्की ज़मीन में धान के बाद गेहूं में आम; मैंगनीज़ सल्फ़ेट छिड़काव के बारे में पूछें।' },
  Cu: { en: 'Copper may be short — ask your KVK.', pa: 'ਤਾਂਬੇ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — KVK ਨੂੰ ਪੁੱਛੋ।', hi: 'तांबे की कमी हो सकती है — KVK से पूछें।' },
  B: { en: 'Boron may be short — ask your KVK whether borax is needed.', pa: 'ਬੋਰਾਨ ਦੀ ਘਾਟ ਹੋ ਸਕਦੀ ਹੈ — KVK ਨੂੰ ਪੁੱਛੋ ਕਿ ਬੋਰੈਕਸ ਦੀ ਲੋੜ ਹੈ ਜਾਂ ਨਹੀਂ।', hi: 'बोरॉन की कमी हो सकती है — KVK से पूछें कि बोरेक्स की ज़रूरत है या नहीं।' },
}

/** "7 of 10 tests low" in the chosen language */
export function outOfTen(key, share, lang) {
  const x = Math.max(0, Math.min(10, Math.round(share * 10)))
  const w = WORD[wordFor(key)][lang] || WORD[wordFor(key)].en
  if (lang === 'pa') return `10 ਵਿੱਚੋਂ ${x} ਟੈਸਟਾਂ ਵਿੱਚ ${w}`
  if (lang === 'hi') return `10 में से ${x} जाँच में ${w}`
  return `${x} of 10 tests ${w}`
}

/** Header line explaining where the numbers come from */
export function basis(s, lang) {
  const n = s.samples.toLocaleString('en-IN')
  if (s.level === 'village') {
    return { en: `${n} Soil Health Card tests from ${s.label}`, pa: `${s.label} ਦੇ ${n} ਸੋਇਲ ਹੈਲਥ ਕਾਰਡ ਟੈਸਟ`, hi: `${s.label} के ${n} सॉयल हेल्थ कार्ड टेस्ट` }[lang]
  }
  if (s.level === 'nearby') {
    return { en: `${n} Soil Health Card tests from ${s.n_villages} villages within ${s.label}`, pa: `${s.label} ਦੇ ਅੰਦਰ ${s.n_villages} ਪਿੰਡਾਂ ਦੇ ${n} ਸੋਇਲ ਹੈਲਥ ਕਾਰਡ ਟੈਸਟ`, hi: `${s.label} के अंदर ${s.n_villages} गाँवों के ${n} सॉयल हेल्थ कार्ड टेस्ट` }[lang]
  }
  return { en: `${n} Soil Health Card tests across ${s.label} district`, pa: `${s.label} ਜ਼ਿਲ੍ਹੇ ਦੇ ${n} ਸੋਇਲ ਹੈਲਥ ਕਾਰਡ ਟੈਸਟ`, hi: `${s.label} ज़िले के ${n} सॉयल हेल्थ कार्ड टेस्ट` }[lang]
}

export const SHC_TEXT = {
  title: { en: 'Soil tests near you', pa: 'ਤੁਹਾਡੇ ਨੇੜੇ ਮਿੱਟੀ ਦੀ ਜਾਂਚ', hi: 'आपके पास मिट्टी की जाँच' },
  none: { en: 'No common shortage in the tests near you.', pa: 'ਨੇੜਲੇ ਟੈਸਟਾਂ ਵਿੱਚ ਕੋਈ ਆਮ ਘਾਟ ਨਹੀਂ ਮਿਲੀ।', hi: 'पास की जाँच में कोई आम कमी नहीं मिली।' },
  ownCard: {
    en: 'These are your neighbours\' results. Your own Soil Health Card decides the dose — get your field tested under the scheme.',
    pa: 'ਇਹ ਤੁਹਾਡੇ ਗੁਆਂਢੀਆਂ ਦੇ ਨਤੀਜੇ ਹਨ। ਖਾਦ ਦੀ ਮਾਤਰਾ ਤੁਹਾਡਾ ਆਪਣਾ ਸੋਇਲ ਹੈਲਥ ਕਾਰਡ ਤੈਅ ਕਰਦਾ ਹੈ — ਸਕੀਮ ਹੇਠ ਆਪਣੇ ਖੇਤ ਦੀ ਜਾਂਚ ਕਰਾਓ।',
    hi: 'ये आपके पड़ोसियों के नतीजे हैं। खाद की मात्रा आपका अपना सॉयल हेल्थ कार्ड तय करता है — योजना के तहत अपने खेत की जाँच कराएँ।',
  },
  step: { en: 'Soil Health Card tests nearby', pa: 'ਨੇੜਲੇ ਸੋਇਲ ਹੈਲਥ ਕਾਰਡ ਟੈਸਟ', hi: 'पास के सॉयल हेल्थ कार्ड टेस्ट' },
}
