/* Film Explorer web page.
 *
 * The pure core below mirrors plug-in/FilmCatalog.lua so the HTML page and the
 * Film Explorer in Lightroom Classic search, filter, count and sort the same
 * way. It has no DOM dependencies and is exported when loaded from Node for the
 * parity tests. The UI part at the bottom is skipped outside the browser.
 */
(function (root) {
  'use strict';

  var FOLD_SPECIAL = {
    'ß': 'ss', 'æ': 'ae', 'Æ': 'AE', 'œ': 'oe', 'Œ': 'OE',
    'ø': 'o', 'Ø': 'O', 'ł': 'l', 'Ł': 'L', 'đ': 'd', 'Đ': 'D',
    'ı': 'i', 'ð': 'd', 'Ð': 'D'
  };

  function fold(value) {
    var text = value === null || value === undefined ? '' : String(value);
    text = text.replace(/[ßæÆœŒøØłŁđĐıðÐ]/g, function (character) { return FOLD_SPECIAL[character]; });
    if (text.normalize) text = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    return text.toLowerCase();
  }

  /* Kept byte-for-byte in step with TYPE_TERMS in FilmCatalog.lua. */
  var TYPE_TERMS = {
    color_negative: 'color negative color negativ szines negativ',
    slide: 'color reversal slide reversal dia diafilm szines forditos',
    bw: 'black white bw fekete feher'
  };

  function pushScalars(value, out) {
    if (typeof value === 'string' || typeof value === 'number') out.push(String(value));
    else if (Array.isArray(value)) value.forEach(function (child) { pushScalars(child, out); });
    else if (value && typeof value === 'object') {
      Object.keys(value).forEach(function (key) { pushScalars(value[key], out); });
    }
  }

  function addText(out, value) {
    if (value !== null && value !== undefined && String(value) !== '') out.push(String(value));
  }

  function searchText(film, primaryOnly) {
    var parts = [];
    addText(parts, film.id);
    addText(parts, film.name);
    addText(parts, film.manufacturer);
    if (typeof film.type === 'string') {
      addText(parts, film.type);
      addText(parts, film.type.replace(/_/g, ' '));
      addText(parts, TYPE_TERMS[film.type]);
    }
    if (typeof film.category === 'string') addText(parts, film.category.replace(/_/g, ' '));
    (Array.isArray(film.tags) ? film.tags : []).forEach(function (tag) {
      addText(parts, String(tag).replace(/_/g, ' '));
    });
    (Array.isArray(film.profiles) ? film.profiles : []).forEach(function (profile) {
      addText(parts, profile.variant);
    });
    var keys = primaryOnly
      ? ['iso', 'speed_label', 'process']
      : ['iso', 'speed_label', 'process', 'description', 'characteristics', 'recommended_use'];
    keys.forEach(function (key) { pushScalars(film[key], parts); });
    (Array.isArray(film.aliases) ? film.aliases : []).forEach(function (alias) { addText(parts, alias); });
    return fold(parts.join(' '));
  }

  function indexCatalog(catalog) {
    (catalog.films || []).forEach(function (film) {
      film._nameFold = fold(film.name);
      film._primarySearch = searchText(film, true);
      film._search = searchText(film, false);
    });
    return catalog;
  }

  function termsOf(query) {
    return fold(query === null || query === undefined ? '' : String(query).trim())
      .split(/\s+/).filter(Boolean);
  }

  function search(catalog, query) {
    var films = (catalog && catalog.films) || [];
    var terms = termsOf(query);
    if (!terms.length) return films.slice();
    var primary = [], secondary = [];
    films.forEach(function (film) {
      var inPrimary = true, inFull = true;
      terms.forEach(function (term) {
        if (film._primarySearch.indexOf(term) === -1) inPrimary = false;
        if (film._search.indexOf(term) === -1) inFull = false;
      });
      if (inPrimary) primary.push(film);
      if (inFull) secondary.push(film);
    });
    return primary.length ? primary : secondary;
  }

  function matchesFilters(film, filters) {
    filters = filters || {};
    function differs(field, wanted) {
      if (wanted === undefined || wanted === null || wanted === '') return false;
      var actual = film[field] === undefined || film[field] === null ? '' : film[field];
      return String(actual) !== String(wanted);
    }
    if (differs('manufacturer', filters.manufacturer)) return false;
    if (differs('type', filters.type)) return false;
    if (differs('iso', filters.iso)) return false;
    return true;
  }

  function hasTag(film, wanted) {
    return (Array.isArray(film.tags) ? film.tags : []).indexOf(wanted) !== -1;
  }

  function isFavoriteId(favorites, id) {
    if (!favorites) return false;
    if (typeof favorites.has === 'function') return favorites.has(id);
    if (Array.isArray(favorites)) return favorites.indexOf(id) !== -1;
    return favorites[id] === true;
  }

  function inCategory(film, category, favorites) {
    if (!category) return false;
    if (category.kind === 'all') return true;
    if (category.kind === 'favorites') return isFavoriteId(favorites, film.id);
    if (category.kind === 'tags') {
      var tags = Array.isArray(category.tags) ? category.tags : [];
      if (!tags.length) return false;
      if (category.match === 'all') {
        return tags.every(function (tag) { return hasTag(film, tag); });
      }
      return tags.some(function (tag) { return hasTag(film, tag); });
    }
    return false;
  }

  function compareNames(a, b) {
    if (a._nameFold !== b._nameFold) return a._nameFold < b._nameFold ? -1 : 1;
    if (a.id === b.id) return 0;
    return a.id < b.id ? -1 : 1;
  }

  function isoValue(film) {
    if (film.iso === null || film.iso === undefined || film.iso === '') return null;
    if (typeof film.iso === 'number') return film.iso === film.iso ? film.iso : null;
    var value = Number(film.iso);
    return value === value ? value : null;
  }

  function sortFilms(films, sort) {
    sort = sort || 'name_asc';
    return (films || []).slice().sort(function (a, b) {
      if (sort === 'name_desc') {
        if (a._nameFold !== b._nameFold) return a._nameFold > b._nameFold ? -1 : 1;
        return a.id < b.id ? -1 : (a.id > b.id ? 1 : 0);
      }
      if (sort === 'manufacturer') {
        var am = fold(a.manufacturer), bm = fold(b.manufacturer);
        if (am !== bm) {
          if (am === '') return 1;
          if (bm === '') return -1;
          return am < bm ? -1 : 1;
        }
        return compareNames(a, b);
      }
      if (sort === 'iso_asc' || sort === 'iso_desc') {
        var ai = isoValue(a), bi = isoValue(b);
        if (ai !== null || bi !== null) {
          if (ai === null) return 1;
          if (bi === null) return -1;
          if (ai !== bi) return (ai < bi) === (sort === 'iso_asc') ? -1 : 1;
        }
        return compareNames(a, b);
      }
      return compareNames(a, b);
    });
  }

  function findCategory(catalog, id) {
    var categories = (catalog && catalog.categories) || [];
    for (var i = 0; i < categories.length; i++) {
      if (categories[i].id === id) return categories[i];
    }
    return null;
  }

  function results(catalog, options) {
    options = options || {};
    var base = [];
    search(catalog, options.query).forEach(function (film) {
      if (matchesFilters(film, options)) base.push(film);
    });
    var categories = (catalog && catalog.categories) || [];
    var counts = {};
    categories.forEach(function (category) {
      var count = 0;
      base.forEach(function (film) {
        if (inCategory(film, category, options.favorites)) count += 1;
      });
      counts[category.id] = count;
    });
    var selected = findCategory(catalog, options.category)
      || findCategory(catalog, 'all') || categories[0] || null;
    var matches = [];
    base.forEach(function (film) {
      if (inCategory(film, selected, options.favorites)) matches.push(film);
    });
    return {
      films: sortFilms(matches, options.sort),
      counts: counts,
      category: selected,
      total: ((catalog && catalog.films) || []).length
    };
  }

  function facets(catalog) {
    var makers = [], makerSeen = {}, types = [], typeSeen = {}, isos = [], isoSeen = {};
    function addUnique(list, seen, value) {
      if (typeof value === 'string' && value !== '' && !seen[value]) {
        seen[value] = true;
        list.push(value);
      }
    }
    ((catalog && catalog.films) || []).forEach(function (film) {
      addUnique(makers, makerSeen, film.manufacturer);
      addUnique(types, typeSeen, film.type);
      if (film.iso !== undefined && film.iso !== null) {
        var value = String(film.iso);
        if (!isoSeen[value]) {
          isoSeen[value] = true;
          isos.push(value);
        }
      }
    });
    function textSort(a, b) {
      var x = fold(a), y = fold(b);
      return x === y ? 0 : (x < y ? -1 : 1);
    }
    makers.sort(textSort);
    types.sort(textSort);
    isos.sort(function (a, b) {
      var an = Number(a), bn = Number(b);
      if (an === an && bn === bn) {
        if (an === bn) return a < b ? -1 : (a > b ? 1 : 0);
        return an < bn ? -1 : 1;
      }
      if (an !== an && bn !== bn) return a < b ? -1 : (a > b ? 1 : 0);
      return an !== an ? 1 : -1;
    });
    return { manufacturers: makers, types: types, isos: isos };
  }

  var ExplorerCore = {
    fold: fold,
    indexCatalog: indexCatalog,
    search: search,
    results: results,
    facets: facets,
    sortFilms: sortFilms,
    matchesFilters: matchesFilters,
    inCategory: inCategory
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = ExplorerCore;
  if (typeof document === 'undefined') return;

  /* ---------------------------------------------------------------------- */
  /* Browser UI                                                             */
  /* ---------------------------------------------------------------------- */

  var DATA = JSON.parse(document.getElementById('film-explorer-catalog').textContent);
  var UI = JSON.parse(document.getElementById('film-explorer-ui').textContent);
  var CATALOG = indexCatalog(DATA);
  var FACETS = facets(CATALOG);
  var FILM_BY_ID = {};
  CATALOG.films.forEach(function (film) { FILM_BY_ID[film.id] = film; });

  var SORTS = [
    ['name_asc', UI.sort_name_asc],
    ['name_desc', UI.sort_name_desc],
    ['manufacturer', UI.sort_manufacturer],
    ['iso_asc', UI.sort_iso_asc],
    ['iso_desc', UI.sort_iso_desc]
  ];
  var SORT_VALUES = SORTS.map(function (entry) { return entry[0]; });

  var searchInput = document.getElementById('search');
  var manufacturerSelect = document.getElementById('manufacturer');
  var typeSelect = document.getElementById('type');
  var isoSelect = document.getElementById('iso');
  var sortSelect = document.getElementById('sort');
  var clearButton = document.getElementById('clear-filters');
  var grid = document.getElementById('grid');
  var emptyBox = document.getElementById('empty');
  var heading = document.getElementById('results-heading');
  var gridButton = document.getElementById('view-grid');
  var listButton = document.getElementById('view-list');
  var detailDialog = document.getElementById('detail');
  var detailBody = document.getElementById('detail-body');
  var detailClose = document.getElementById('detail-close');
  var searchIcon = document.getElementById('search-icon');
  var logo = document.getElementById('brand-logo');

  var categoryNodes = [];
  var openFilmId = null;
  var detailOpener = null;
  var state = readHash();

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function format(template, args) {
    return String(template).replace(/\{(\d+)\}/g, function (match, index) {
      var value = args[Number(index)];
      return value === undefined ? match : String(value);
    });
  }

  function typeLabel(kind) {
    if (typeof kind !== 'string' || kind === '') return '';
    return UI['type_' + kind] || kind;
  }

  function categoryLabel(category) {
    var labels = category && category.labels ? category.labels : {};
    return labels.en || String(category && category.id || '');
  }

  function metadataText(film, withCinema, withProcess) {
    var parts = [];
    if (typeof film.manufacturer === 'string' && film.manufacturer !== '') parts.push(film.manufacturer);
    var kind = typeLabel(film.type);
    if (kind !== '') parts.push(kind);
    if (typeof film.speed_label === 'string' && film.speed_label !== '') parts.push(film.speed_label);
    else if (film.iso !== undefined && film.iso !== null) parts.push('ISO ' + String(film.iso));
    if (withProcess !== false && typeof film.process === 'string' && film.process !== '') {
      parts.push(film.process);
    }
    if (withCinema && (Array.isArray(film.tags) ? film.tags : []).indexOf('cinema') !== -1) {
      parts.push(UI.tag_cinema);
    }
    return parts.join(' · ');
  }

  function variantLabel(profile) {
    if (!profile) return '';
    if (profile.variant === 'base') return UI.variant_base;
    if (profile.variant === 'push1' || profile.variant === 'push2') {
      var stops = profile.push_stops !== undefined && profile.push_stops !== null
        ? Number(profile.push_stops)
        : (profile.variant === 'push1' ? 1 : 2);
      return format(UI.variant_push, [stops]);
    }
    return profile.label || profile.variant || profile.id;
  }

  function fieldText(value) {
    if (typeof value === 'string') return value.trim();
    if (typeof value === 'number') return String(value);
    if (Array.isArray(value)) {
      return value.map(fieldText).filter(Boolean).join('\n');
    }
    if (value && typeof value === 'object') {
      return Object.keys(value).map(function (key) { return fieldText(value[key]); })
        .filter(Boolean).join('\n');
    }
    return '';
  }

  function safeUrl(value) {
    return typeof value === 'string' && /^https?:\/\//i.test(value) ? value : null;
  }

  function asset(relative) {
    if (typeof relative !== 'string' || relative === '') return '../resources/preview_placeholder.png';
    return '../' + relative.replace(/^\/+/, '');
  }

  function fallbackImage(event) {
    var image = event.currentTarget || event.target;
    if (!image) return;
    image.removeEventListener('error', fallbackImage);
    image.src = '../resources/preview_placeholder.png';
  }

  /* State and URL fragment. The fragment is written by the Lightroom plug-in
   * when it opens this page, so favorites, search and filters come along. */
  function defaultState() {
    return {
      query: '', category: 'all', manufacturer: '', type: '', iso: '',
      sort: 'name_asc', view: 'grid', film: null, favorites: new Set()
    };
  }

  function readHash() {
    var next = defaultState();
    var text = String(location.hash || '').replace(/^#/, '');
    if (text === '') return next;
    var params;
    try { params = new URLSearchParams(text); } catch (error) { return next; }
    next.query = params.get('q') || '';
    var category = params.get('category') || '';
    next.category = findCategory(CATALOG, category) ? category : 'all';
    var manufacturer = params.get('manufacturer') || '';
    next.manufacturer = FACETS.manufacturers.indexOf(manufacturer) !== -1 ? manufacturer : '';
    var type = params.get('type') || '';
    next.type = FACETS.types.indexOf(type) !== -1 ? type : '';
    var iso = params.get('iso') || '';
    next.iso = FACETS.isos.indexOf(iso) !== -1 ? iso : '';
    var sort = params.get('sort') || '';
    next.sort = SORT_VALUES.indexOf(sort) !== -1 ? sort : 'name_asc';
    next.view = params.get('view') === 'list' ? 'list' : 'grid';
    var film = params.get('film') || '';
    next.film = FILM_BY_ID[film] ? film : null;
    var favorites = params.get('fav') || '';
    favorites.split(',').forEach(function (id) { if (id) next.favorites.add(id); });
    return next;
  }

  function hashFor(current) {
    var parts = [];
    function add(key, value) {
      if (value === undefined || value === null) return;
      value = String(value);
      if (value === '') return;
      parts.push(key + '=' + encodeURIComponent(value));
    }
    if (current.favorites.size) add('fav', Array.from(current.favorites).sort().join(','));
    add('q', current.query.trim());
    if (current.category !== 'all') add('category', current.category);
    add('manufacturer', current.manufacturer);
    add('type', current.type);
    add('iso', current.iso);
    if (current.sort !== 'name_asc') add('sort', current.sort);
    if (current.view === 'list') add('view', 'list');
    add('film', current.film || '');
    return parts.join('&');
  }

  function writeHash() {
    var hash = hashFor(state);
    var base = location.href.split('#')[0];
    try {
      history.replaceState(null, '', base + (hash ? '#' + hash : ''));
    } catch (error) {
      /* file:// pages in older browsers keep the current address; the view
         already reflects the state and nothing else depends on the write. */
    }
  }

  function hasActiveFilters() {
    return state.manufacturer !== '' || state.type !== '' || state.iso !== '';
  }

  function selection() {
    return results(CATALOG, {
      query: state.query,
      category: state.category,
      manufacturer: state.manufacturer,
      type: state.type,
      iso: state.iso,
      sort: state.sort,
      favorites: state.favorites
    });
  }

  function resultsText(selected) {
    var query = state.query.trim();
    if (query !== '') return format(UI.results_query, [selected.films.length, selected.total, query]);
    if (selected.films.length !== selected.total) {
      return format(UI.results_filtered, [selected.films.length, selected.total]);
    }
    return format(UI.results_all, [selected.total]);
  }

  function fillSelect(select, items) {
    select.textContent = '';
    items.forEach(function (item) {
      var option = document.createElement('option');
      option.value = item.value;
      option.textContent = item.label;
      select.appendChild(option);
    });
  }

  function buildControls() {
    fillSelect(manufacturerSelect, [{ value: '', label: UI.any_manufacturer }]
      .concat(FACETS.manufacturers.map(function (maker) { return { value: maker, label: maker }; })));
    fillSelect(typeSelect, [{ value: '', label: UI.any_type }]
      .concat(FACETS.types.map(function (kind) { return { value: kind, label: typeLabel(kind) }; })));
    fillSelect(isoSelect, [{ value: '', label: UI.any_iso }]
      .concat(FACETS.isos.map(function (iso) { return { value: iso, label: 'ISO ' + iso }; })));
    fillSelect(sortSelect, SORTS.map(function (entry) {
      return { value: entry[0], label: entry[1] };
    }));
    isoSelect.disabled = FACETS.isos.length === 0;

    var wrap = document.getElementById('categories');
    wrap.textContent = '';
    CATALOG.categories.forEach(function (category) {
      var label = el('label', 'category');
      var input = document.createElement('input');
      input.type = 'radio';
      input.name = 'category';
      input.value = category.id;
      input.className = 'category-input';
      input.addEventListener('change', function () {
        if (!input.checked) return;
        state.category = category.id;
        render();
        writeHash();
      });
      var name = el('span', 'category-name', categoryLabel(category));
      var count = el('span', 'category-count', '(0)');
      label.appendChild(input);
      label.appendChild(name);
      label.appendChild(count);
      wrap.appendChild(label);
      categoryNodes.push({ category: category, input: input, count: count });
    });
  }

  function syncControls() {
    if (searchInput.value !== state.query) searchInput.value = state.query;
    manufacturerSelect.value = state.manufacturer;
    typeSelect.value = state.type;
    isoSelect.value = state.iso;
    sortSelect.value = state.sort;
  }

  function updateTitle() {
    var film = state.film ? FILM_BY_ID[state.film] : null;
    document.title = (film ? film.name + ' – ' : '') + 'spektrafilm – Film Explorer';
  }

  function buildCard(film, index) {
    var card = el('article', 'card');
    card.dataset.id = film.id;

    var media = el('button', 'card-media');
    media.type = 'button';
    media.setAttribute('aria-label', format(UI.details_tip, [film.name]));
    media.setAttribute('aria-haspopup', 'dialog');
    media.addEventListener('click', function () { openDetail(film.id, media); });
    var image = document.createElement('img');
    image.src = asset(film.thumbnail);
    image.alt = film.image && film.image.alt ? film.image.alt : film.name;
    image.width = 384;
    image.height = 256;
    image.loading = index < 4 ? 'eager' : 'lazy';
    image.decoding = 'async';
    image.addEventListener('error', fallbackImage);
    media.appendChild(image);
    card.appendChild(media);

    var body = el('div', 'card-body');
    body.appendChild(el('h3', 'card-name', film.name));
    var meta = metadataText(film, true, false);
    if (meta !== '') body.appendChild(el('p', 'card-meta', meta));
    var description = fieldText(film.description);
    if (description !== '') body.appendChild(el('p', 'card-desc', description));
    card.appendChild(body);

    var actions = el('div', 'card-actions');
    var details = el('button', 'btn-details', UI.details);
    details.type = 'button';
    details.setAttribute('aria-label', format(UI.details_tip, [film.name]));
    details.setAttribute('aria-haspopup', 'dialog');
    details.addEventListener('click', function () { openDetail(film.id, details); });
    actions.appendChild(details);
    card.appendChild(actions);
    return card;
  }

  function renderResults(selected) {
    grid.className = 'grid' + (state.view === 'list' ? ' is-list' : '');
    grid.textContent = '';
    var fragment = document.createDocumentFragment();
    selected.films.forEach(function (film, index) {
      fragment.appendChild(buildCard(film, index));
    });
    grid.appendChild(fragment);
    grid.hidden = selected.films.length === 0;
  }

  function clearSearch() {
    state.query = '';
    render();
    writeHash();
  }

  function clearFilters() {
    state.manufacturer = '';
    state.type = '';
    state.iso = '';
    render();
    writeHash();
  }

  function showAll() {
    state.query = '';
    state.category = 'all';
    state.manufacturer = '';
    state.type = '';
    state.iso = '';
    state.film = null;
    render();
    writeHash();
  }

  function renderEmpty(selected) {
    emptyBox.textContent = '';
    if (selected.films.length > 0) {
      emptyBox.hidden = true;
      return;
    }
    emptyBox.hidden = false;
    var titleKey, buttonKey, action;
    if (selected.total === 0) {
      titleKey = 'empty_catalog';
    } else if (state.query.trim() !== '') {
      titleKey = 'no_results'; buttonKey = 'clear_search'; action = clearSearch;
    } else if (hasActiveFilters()) {
      titleKey = 'no_filter_results'; buttonKey = 'clear_filters'; action = clearFilters;
    } else if (selected.category && selected.category.kind !== 'all') {
      titleKey = 'no_category_results'; buttonKey = 'show_all'; action = showAll;
    } else {
      titleKey = 'no_results';
    }
    emptyBox.appendChild(el('p', '', UI[titleKey]));
    if (buttonKey) {
      var button = el('button', 'btn-details', UI[buttonKey]);
      button.type = 'button';
      button.addEventListener('click', action);
      emptyBox.appendChild(button);
    }
  }

  function renderViewToggle() {
    gridButton.setAttribute('aria-pressed', state.view === 'grid' ? 'true' : 'false');
    listButton.setAttribute('aria-pressed', state.view === 'list' ? 'true' : 'false');
  }

  function render() {
    var selected = selection();
    heading.textContent = resultsText(selected);
    categoryNodes.forEach(function (node) {
      node.input.checked = node.category.id === (selected.category && selected.category.id);
      node.count.textContent = '(' + (selected.counts[node.category.id] || 0) + ')';
    });
    clearButton.disabled = !hasActiveFilters();
    syncControls();
    renderResults(selected);
    renderEmpty(selected);
    renderViewToggle();
    updateTitle();
    syncDetail();
  }

  function appendCreditToken(container, token, value) {
    if (!value) return;
    var href = token === 'photographer' ? null : safeUrl(token === 'source' ? value.page_url : value.license_url);
    if (href) {
      var link = el('a', '', value.text);
      link.href = href;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      container.appendChild(link);
    } else {
      container.appendChild(document.createTextNode(value.text));
    }
  }

  function buildCredit(film) {
    var image = film.image;
    if (!image || image.kind !== 'simulation' || typeof image.photographer !== 'string') return null;
    var values = {
      photographer: { text: image.photographer },
      source: { text: image.source || '', page_url: image.source_page },
      license: { text: image.license || '', license_url: image.license_url }
    };
    var template = UI.sample_credit;
    var pattern = /\{(photographer|source|license)\}/g;
    var paragraph = el('p', 'credit');
    var last = 0, match;
    while ((match = pattern.exec(template)) !== null) {
      if (match.index > last) paragraph.appendChild(document.createTextNode(template.slice(last, match.index)));
      appendCreditToken(paragraph, match[1], values[match[1]]);
      last = pattern.lastIndex;
    }
    if (last < template.length) paragraph.appendChild(document.createTextNode(template.slice(last)));
    if (typeof image.alt === 'string' && image.alt !== '') paragraph.title = image.alt;
    return paragraph;
  }

  function buildDetail(film) {
    detailBody.textContent = '';

    var hero = el('div', 'detail-hero');
    var image = document.createElement('img');
    image.src = asset(film.image && film.image.file ? film.image.file : film.thumbnail);
    image.alt = film.image && film.image.alt ? film.image.alt : film.name;
    image.width = 960;
    image.height = 640;
    image.decoding = 'async';
    image.addEventListener('error', fallbackImage);
    hero.appendChild(image);
    detailBody.appendChild(hero);

    var content = el('div', 'detail-content');
    var title = el('h2', '', film.name);
    title.id = 'detail-title';
    content.appendChild(title);
    var meta = metadataText(film, false);
    if (meta !== '') content.appendChild(el('p', 'detail-meta', meta));
    var credit = buildCredit(film);
    if (credit) content.appendChild(credit);

    [
      ['description', UI.field_description],
      ['characteristics', UI.field_characteristics],
      ['recommended_use', UI.field_recommended_use],
      ['notes', UI.field_notes]
    ].forEach(function (entry) {
      var text = fieldText(film[entry[0]]);
      if (text === '') return;
      var section = el('section', 'detail-section');
      section.appendChild(el('h3', '', entry[1]));
      section.appendChild(el('p', '', text));
      content.appendChild(section);
    });

    var profiles = Array.isArray(film.profiles) ? film.profiles : [];
    var profileSection = el('section', 'detail-section');
    profileSection.appendChild(el('h3', '', UI.profile_section));
    if (profiles.length > 0) {
      var profileList = el('ul', 'profile-list');
      profiles.forEach(function (profile) {
        profileList.appendChild(el('li', 'profile-chip', variantLabel(profile)));
      });
      profileSection.appendChild(profileList);
      if (profiles.length > 1) profileSection.appendChild(el('p', 'profile-hint', UI.profile_hint));
    } else {
      profileSection.appendChild(el('p', '', UI.profile_none));
    }
    content.appendChild(profileSection);

    var examples = film.examples;
    var examplesUrl = examples ? safeUrl(examples.url) : null;
    if (examplesUrl) {
      var examplesSection = el('section', 'detail-section detail-examples');
      examplesSection.appendChild(el('h3', '', UI.examples_section));
      var examplesSource = typeof examples.source === 'string' && examples.source !== ''
        ? examples.source
        : 'Lomography';
      examplesSection.appendChild(el('p', 'examples-hint', format(UI.examples_hint, [examplesSource])));
      var examplesLink = el('a', 'btn-examples', format(UI.examples_link, [examplesSource]));
      examplesLink.href = examplesUrl;
      examplesLink.target = '_blank';
      examplesLink.rel = 'noopener noreferrer';
      examplesSection.appendChild(examplesLink);
      content.appendChild(examplesSection);
    }

    content.appendChild(el('p', 'detail-note', UI.profile_footer));
    detailBody.appendChild(content);
  }

  function syncDetail() {
    var film = state.film ? FILM_BY_ID[state.film] : null;
    if (!film) {
      if (openFilmId) detailDialog.close();
      return;
    }
    if (openFilmId === film.id) return;
    buildDetail(film);
    openFilmId = film.id;
    if (!detailDialog.open) {
      detailDialog.showModal();
      document.documentElement.classList.add('modal-open');
    }
    detailBody.scrollTop = 0;
  }

  function focusAfterDetail(id) {
    var cards = document.querySelectorAll('.card');
    for (var i = 0; i < cards.length; i++) {
      if (cards[i].dataset.id === id) {
        var button = cards[i].querySelector('.btn-details');
        if (button) { button.focus(); return; }
      }
    }
    searchInput.focus();
  }

  function openDetail(id, opener) {
    if (!FILM_BY_ID[id]) return;
    state.film = id;
    detailOpener = opener || null;
    writeHash();
    syncDetail();
    updateTitle();
  }

  function setView(view) {
    if (state.view === view || (view !== 'grid' && view !== 'list')) return;
    state.view = view;
    render();
    writeHash();
  }

  function bindEvents() {
    searchInput.addEventListener('input', function () {
      state.query = searchInput.value;
      render();
      writeHash();
    });
    manufacturerSelect.addEventListener('change', function () {
      state.manufacturer = manufacturerSelect.value;
      render();
      writeHash();
    });
    typeSelect.addEventListener('change', function () {
      state.type = typeSelect.value;
      render();
      writeHash();
    });
    isoSelect.addEventListener('change', function () {
      state.iso = isoSelect.value;
      render();
      writeHash();
    });
    sortSelect.addEventListener('change', function () {
      state.sort = SORT_VALUES.indexOf(sortSelect.value) !== -1 ? sortSelect.value : 'name_asc';
      render();
      writeHash();
    });
    clearButton.addEventListener('click', clearFilters);
    gridButton.addEventListener('click', function () { setView('grid'); });
    listButton.addEventListener('click', function () { setView('list'); });

    detailClose.addEventListener('click', function () { detailDialog.close(); });
    detailDialog.addEventListener('click', function (event) {
      if (event.target === detailDialog) detailDialog.close();
    });
    detailDialog.addEventListener('close', function () {
      document.documentElement.classList.remove('modal-open');
      var closedId = openFilmId;
      var opener = detailOpener;
      openFilmId = null;
      detailOpener = null;
      if (state.film) {
        state.film = null;
        writeHash();
        updateTitle();
      }
      if (opener && opener.isConnected) opener.focus();
      else if (closedId) focusAfterDetail(closedId);
    });

    window.addEventListener('hashchange', function () {
      state = readHash();
      render();
    });
  }

  function init() {
    if (searchIcon) {
      /* The icon is decorative and defined in the template; nothing to load. */
      searchIcon.setAttribute('aria-hidden', 'true');
    }
    if (logo) {
      logo.addEventListener('error', function () {
        logo.hidden = true;
      });
    }
    buildControls();
    bindEvents();
    state = readHash();
    render();
    writeHash();
  }

  init();
})(typeof globalThis !== 'undefined' ? globalThis : this);
