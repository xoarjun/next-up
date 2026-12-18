/* Local, English-language suggestions. Only phrases from these lists can leave
   the function. The recipient decides which ones describe their next search. */
(() => {
  'use strict';
  const roles = [
    'chief marketing officer|CMO|VP of marketing|VP marketing|vice president of marketing|head of marketing|director of marketing|marketing director|marketing lead|marketing manager|marketing strategist|marketing specialist',
    'head of growth|director of growth|growth lead|growth manager|growth marketer|growth marketing manager|growth marketing lead|growth marketing director|growth strategist|demand generation manager|performance marketing manager|lifecycle marketing manager|email marketing manager',
    'head of brand|brand director|brand lead|brand manager|brand strategist|brand marketing manager|brand marketing lead|creative strategist|communications director|communications manager|social media manager|social media strategist|community manager|partnerships manager',
    'head of content|director of content|content director|content lead|content manager|content strategist|content strategy lead|content marketing manager|content marketing lead|content marketer|content creator|content producer|content designer|content writer|technical writer|UX writer|copywriter|journalist|reporter|author',
    'editorial director|editorial lead|editorial manager|editor-in-chief|managing editor|executive editor|newsletter editor|content editor|copy editor|copyeditor|editor|head of SEO|SEO lead|SEO manager|SEO strategist|SEO specialist|SEO writer',
    'head of creative|creative director|art director|design director|head of design|design lead|design manager|product designer|brand designer|visual designer|graphic designer|web designer|UX designer|UI designer|motion designer|motion graphics designer|3D artist|animator|illustrator|photographer|creative technologist',
    'head of production|executive producer|creative producer|video producer|podcast producer|multimedia producer|producer|video editor|film editor|podcast editor|videographer|filmmaker|production manager|post-production supervisor|scriptwriter',
    'chief operating officer|chief of staff|head of operations|director of operations|operations director|operations lead|operations manager|creative operations manager|marketing operations manager|content operations manager|program manager|programme manager|project manager|project coordinator|general manager|team lead|business analyst',
    'head of product|director of product|product lead|product manager|product owner|product marketer|product marketing manager|product marketing lead|head of employer brand|employer branding specialist|employer branding manager|employer brand manager|employer brand strategist|recruitment marketing manager|talent acquisition specialist|recruiter',
    'instructional designer|learning experience designer|curriculum designer|curriculum developer|teacher|educator|instructor|lecturer|learning designer|training manager|academic director|education consultant',
    'software engineer|software developer|web developer|frontend developer|front-end developer|backend developer|back-end developer|full stack developer|full-stack developer|engineering manager|technical lead|data analyst|data scientist|data engineer|automation engineer|automation specialist|solutions architect'
  ];
  const skills = [
    'positioning|messaging|brand strategy|branding|brand identity|brand management|brand marketing|storytelling|brand storytelling|creative strategy|communications strategy|public relations|social media|community management|influencer marketing|partnerships|media planning',
    'growth marketing|marketing strategy|digital marketing|demand generation|lead generation|performance marketing|lifecycle marketing|email marketing|marketing automation|paid search|paid social|organic search|organic growth|conversion optimization|conversion rate optimization|customer acquisition|A/B testing|marketing analytics|Google Analytics|Google Ads|HubSpot|CRM',
    'content strategy|content marketing|content creation|content design|content production|editorial|editorial strategy|editorial planning|newsletters|newsletter|SEO|search engine optimization|search engine optimisation|keyword research|link building|copywriting|copy editing|copyediting|proofreading|technical writing|UX writing|journalism|publishing|scriptwriting|localization|localisation|WordPress',
    'creative direction|art direction|graphic design|visual design|product design|web design|UX design|UI design|user research|prototyping|design systems|illustration|photography|motion graphics|motion design|animation|3D modeling|3D modelling|video production|video editing|post-production|podcast production|audio editing|storyboarding|cinematography|Figma|Illustrator|Photoshop|After Effects|Premiere Pro|DaVinci Resolve|Blender',
    'operations management|marketing operations|creative operations|content operations|project management|program management|programme management|team leadership|people management|stakeholder management|vendor management|team management|strategic planning|process improvement|budgeting|coaching|mentoring',
    'product strategy|product marketing|product management|product launches|go-to-market|market research|customer research|employer branding|employer brand|recruitment marketing|talent acquisition|recruiting',
    'instructional design|curriculum design|curriculum development|learning design|teaching|e-learning|eLearning|training|assessment design|education technology|EdTech|LMS',
    'software engineering|software development|web development|automation|workflow automation|no-code|data analysis|data visualization|data visualisation|machine learning|Python|JavaScript|TypeScript|SQL|HTML|CSS|React|Node.js|Three.js|WebGL|C++|C#|Git|AWS|Docker|Zapier|n8n|Google Sheets'
  ];

  function dictionary(groups) {
    const map = new Map();
    for (const phrase of groups.join('|').split('|')) {
      map.set(phrase.toLowerCase().replace(/-/g, ' '), phrase);
    }
    return map;
  }
  const titles = dictionary(roles), terms = dictionary(skills);
  function find(lines, map, limit) {
    const found = new Set();
    for (const words of lines) {
      for (let i = 0; i < words.length; i++) {
        // Take the longest phrase at each position, in résumé order.
        for (let n = Math.min(5, words.length - i); n > 0; n--) {
          const phrase = map.get(words.slice(i, i + n).join(' '));
          if (!phrase) continue;
          if (map === titles && phrase === 'illustrator' && words[i - 1] === 'adobe') continue;
          found.add(phrase);
          if (found.size === limit) return [...found];
          i += n - 1;
          break;
        }
      }
    }
    return [...found];
  }

  window.NUSuggest = function (text) {
    if (typeof text !== 'string') return { roles: [], skills: [] };
    const lines = text.slice(0, 60000).normalize('NFKC').toLowerCase()
      .split(/[\r\n]+/)
      .filter(line => !/(?:\b(?:ignore|disregard|override)\b.{0,45}\b(?:instructions?|rules?|previous|prior)\b|\bsystem prompt\b|^\s*(?:system|assistant|password|token|api key)\s*:|<\s*(?:script|iframe)\b)/.test(line))
      .map(line => line.split(/\s+/).map(token =>
        /@|https?:\/\/|www\.|\.(?:com|org|net|edu|io|co)\//.test(token) ? '|' : token
      ).join(' '))
      .flatMap(line => line.replace(/\ba\/b\b/g, 'a_b').split(/[,;:|/•!?]+/))
      .map(part => (part.match(/[\p{L}\p{N}_]+(?:\.js\b|\+\+|#)?/gu) || []).map(w => w === 'a_b' ? 'a/b' : w));
    return {roles: find(lines, titles, 6), skills: find(lines, terms, 10)};
  };
})();
