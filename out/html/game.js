(function() {
  var game;
  var ui;

  var DateOptions = {hour: 'numeric',
                 minute: 'numeric',
                 second: 'numeric',
                 year: 'numeric',
                 month: 'short',
                 day: 'numeric' };

  var main = function(dendryUI) {
    ui = dendryUI;
    game = ui.game;

    // Add your custom code here.
  };

  var TITLE = "Social Democracy: An Alternate History" + '_' + "Autumn Chen";

  // the url is a link to game.json
  // test url: https://aucchen.github.io/social_democracy_mods/v0.1.json
  // TODO; 
  window.loadMod = function(url) {
      ui.loadGame(url);
  };

  window.loadGerman = function() {
      ui.loadGame('game-de.json');
      dendryUI.language = "de";
      localStorage[game.title + '_language'] = "de";
      var text_label_map_ids = {
          // top-level
          'main_tab': "Haupt",
          'politics_tab': "Politik",
          'paramilitary_tab': "Militär",
          'poll_tab': "Wahl",
          'stats-link': "Bibliothek",
          'save-link': "Speichern/Laden",
          'options-link': "Einstellungen",
          // options
          "currently_playing_text": "Momentan spielt:",
          "music_header_text": "Musik",
          "next_song_text": "Nächstes Lied",
          "settings_text": "Einstellung",
          "backgrounds_text": "Hintergründe:",
          "event_images_text": "Ereignisbilder:",
          "animations_text": "Animationen:",
          "music_text": "Musik:",
          "color_scheme_text": "Farbschema:",
          "light_mode_label": "Hell",
          "dark_mode_label": "Dunkel",
          "font_size_text": "Schriftgröße:",
          "decrease_font_button": "- verkleinern",
          "increase_font_button": "+ vergrößern",
          // save/load menu
          "import_save_label": "Importiere Speicherstand:"
      };
      var text_label_map_classes = {
          //"save_button":"Speichern",
          "delete_button": "Löschen",
          "export_button": "Exportieren",
          "load_button": "Laden",
          "label_on": "An",
          "label_off": "Aus",
          "close_button": "Schließen"
      }
      for (var elementId in text_label_map_ids) {
          document.getElementById(elementId).textContent = text_label_map_ids[elementId];
      }
      for (var className in text_label_map_classes) {
          for (var element of document.getElementsByClassName(className)) {
              element.textContent = text_label_map_classes[className];
          }
      }
  };

  window.loadEnglish = function() {
      ui.loadGame('game.json');
      dendryUI.language = "en";
      localStorage[game.title + '_language'] = "en";
      var text_label_map_ids = {
          // top-level
          'main_tab': "Main",
          'politics_tab': "Politics",
          'paramilitary_tab': "Defense",
          'poll_tab': "Polls",
          'stats-link': "Library",
          'save-link': "Save/Load",
          'options-link': "Options",
          // options
          "currently_playing_text": "Currently playing:",
          "music_header_text": "Music",
          "next_song_text": "Next song",
          "settings_text": "Settings",
          "backgrounds_text": "Backgrounds:",
          "event_images_text": "Event images:",
          "animations_text": "Animations:",
          "music_text": "Music:",
          "color_scheme_text": "Color scheme:",
          "light_mode_label": "Light mode",
          "dark_mode_label": "Dark mode",
          "font_size_text": "Font size:",
          "decrease_font_button": "- decrease",
          "increase_font_button": "+ increase",
          // save/load menu
          "import_save_label": "Import save file:"
      };
      var text_label_map_classes = {
          //"save_button":"Save",
          "delete_button": "Delete",
          "export_button": "Export",
          "load_button": "Load",
          "label_on": "On",
          "label_off": "Off",
          "close_button": "Close"
      }
      for (var elementId in text_label_map_ids) {
          document.getElementById(elementId).textContent = text_label_map_ids[elementId];
      }
      for (var className in text_label_map_classes) {
          for (var element of document.getElementsByClassName(className)) {
              element.textContent = text_label_map_classes[className];
          }
      }
  };

  // save/load buttons
  window.updateSaveButtons = function() {
      if (window.dendryUI.language && window.dendryUI.language == "de") {
          for (var element of document.getElementsByClassName("save_button")) {
              if (element.textContent == "Save") {
                  element.textContent = "Speichern";
              } else if (element.textContent == "Load") {
                  element.textContent = "Laden";
              }
          } 
      }
      else {
          for (var element of document.getElementsByClassName("save_button")) {
              if (element.textContent == "Speichern") {
                  element.textContent = "Save";
              } else if (element.textContent == "Laden") {
                  element.textContent = "Load";
              }
          }
      }
  };

  window.onSave = function() {
      window.updateSaveButtons();
  };

  window.onPopulateSaveSlots = function() {
      window.updateSaveButtons();
  };

  window.showStats = function() {
    if (window.dendryUI.dendryEngine.state.sceneId.startsWith('library')) {
        window.dendryUI.dendryEngine.goToScene('backSpecialScene');
    } else {
        window.dendryUI.dendryEngine.goToScene('library');
    }
  };

  window.showMods = function() {
    window.hideOptions();
    if (window.dendryUI.dendryEngine.state.sceneId.startsWith('mod_loader')) {
        window.dendryUI.dendryEngine.goToScene('backSpecialScene');
    } else {
        window.dendryUI.dendryEngine.goToScene('mod_loader');
    }
  };

  // TODO: update audio displays
  window.updateAudio = function(song) {
      var now_playing = document.getElementById('currently_playing');
      if (song) {
          var a = song.split('/');
          now_playing.textContent = a[a.length-1];
      } else {
          var s = window.dendryUI.currentAudioURL;
          var a = s.split('/');
          now_playing.textContent = a[a.length-1];
      }
  };

  // sets the volume
  window.setVolume = function(volume) {
      if (window.dendryUI.currentAudio) {
          window.dendryUI.volume = volume/100;
          window.dendryUI.currentAudio.volume = volume/100;
      }
  };

  // go to the next song - this just sets the time to 9999 lol.
  window.shuffle = function() {
      if (window.dendryUI.currentAudio) {
          window.dendryUI.currentAudio.currentTime = 9999;
      }
  };

  // toggles pause or play of music
  window.togglePausePlay = function() {
      if (window.dendryUI.currentAudio) {
          if (window.dendryUI.currentAudio.paused) {
            window.dendryUI.currentAudio.play();
            document.getElementById('pause-button-image').style.display = "inline";
            document.getElementById('play-button-image').style.display = "none";
            document.getElementById('pause-button');
            document.getElementById('pause-button-text').textContent = window.i18nZh.t('pause'); // i18n-zh
          } else {
            window.dendryUI.currentAudio.pause();
            document.getElementById('play-button-image').style.display = "inline";
            document.getElementById('pause-button-image').style.display = "none";
            document.getElementById('pause-button-text').textContent = window.i18nZh.t('play'); // i18n-zh
          }
      }
  };
  
  window.showOptions = function() {
      var save_element = document.getElementById('options');
      window.populateOptions();
      save_element.style.display = "block";
      if (!save_element.onclick) {
          save_element.onclick = function(evt) {
              var target = evt.target;
              var save_element = document.getElementById('options');
              if (target == save_element) {
                  window.hideOptions();
              }
          };
      }
  };

  window.hideOptions = function() {
      var save_element = document.getElementById('options');
      save_element.style.display = "none";
  };

  window.disableBg = function() {
      window.dendryUI.disable_bg = true;
      document.body.style.backgroundImage = 'none';
      window.dendryUI.saveSettings();
  };

  window.enableBg = function() {
      window.dendryUI.disable_bg = false;
      window.dendryUI.setBg(window.dendryUI.dendryEngine.state.bg);
      window.dendryUI.saveSettings();
  };

  window.disableAnimate = function() {
      window.dendryUI.animate = false;
      window.dendryUI.saveSettings();
  };

  window.enableAnimate = function() {
      window.dendryUI.animate = true;
      window.dendryUI.saveSettings();
  };

  window.disableAnimateBg = function() {
      window.dendryUI.animate_bg = false;
      window.dendryUI.saveSettings();
  };

  window.enableAnimateBg = function() {
      window.dendryUI.animate_bg = true;
      window.dendryUI.saveSettings();
  };

  window.disableAudio = function() {
      window.dendryUI.toggle_audio(false);
      window.dendryUI.saveSettings();
  };

  window.enableAudio = function() {
      window.dendryUI.toggle_audio(true);
      window.dendryUI.saveSettings();
  };

  window.enableImages = function() {
      window.dendryUI.show_portraits = true;
      window.dendryUI.saveSettings();
  };

  window.disableImages = function() {
      window.dendryUI.show_portraits = false;
      window.dendryUI.saveSettings();
  };

  window.enableLightMode = function() {
      window.dendryUI.dark_mode = false;
      document.body.classList.remove('dark-mode');
      window.dendryUI.saveSettings();
  };
  window.enableDarkMode = function() {
      window.dendryUI.dark_mode = true;
      document.body.classList.add('dark-mode');
      window.dendryUI.saveSettings();
  };

  // populates the checkboxes in the options view
  window.populateOptions = function() {
    var disable_bg = window.dendryUI.disable_bg;
    var animate = window.dendryUI.animate;
    var disable_audio = window.dendryUI.disable_audio;
    var show_portraits = window.dendryUI.show_portraits;
    if (disable_bg) {
        $('#backgrounds_no')[0].checked = true;
    } else {
        $('#backgrounds_yes')[0].checked = true;
    }
    if (animate) {
        $('#animate_yes')[0].checked = true;
    } else {
        $('#animate_no')[0].checked = true;
    }
    if (disable_audio) {
        $('#audio_no')[0].checked = true;
    } else {
        $('#audio_yes')[0].checked = true;
    }
    if (show_portraits) {
        $('#images_yes')[0].checked = true;
    } else {
        $('#images_no')[0].checked = true;
    }
    if (window.dendryUI.dark_mode) {
        $('#dark_mode')[0].checked = true;
    } else {
        $('#light_mode')[0].checked = true;
    }
    if (window.dendryUI.language) {
        if (window.dendryUI.language == "de") {
            $('#german')[0].checked = true;
        } else {
            $('#english')[0].checked = true;
        }
    } else {
        $('#english')[0].checked = true;
    }
  };

  
  // This function allows you to modify the text before it's displayed.
  // E.g. wrapping chat-like messages in spans.
  window.displayText = function(text) {
      return window.i18nZh.displayText(text); // i18n-zh
  };

  // This function allows you to do something in response to signals.
  window.handleSignal = function(signal, event, scene_id) {
  };
  
  // This function runs on a new page. Right now, this auto-saves.
  window.onNewPage = function() {
    var scene = window.dendryUI.dendryEngine.state.sceneId;
    if (scene != 'root' && !window.justLoaded) {
        window.dendryUI.autosave();
    }
    if (window.justLoaded) {
        window.justLoaded = false;
    }
  };

  // TODO: have some code for tabbed sidebar browsing.
  window.updateSidebar = function() {
      $('#qualities').empty();
      var scene = dendryUI.game.scenes[window.statusTab];
      dendryUI.dendryEngine._runActions(scene.onArrival);
      var displayContent = dendryUI.dendryEngine._makeDisplayContent(scene.content, true);
      $('#qualities').append(dendryUI.contentToHTML.convert(displayContent));
  };

  window.changeTab = function(newTab, tabId) {
      if (tabId == 'poll_tab' && dendryUI.dendryEngine.state.qualities.historical_mode) {
          window.alert(window.i18nZh.t('polls_unavailable_alert')); // i18n-zh
          return;
      }
      var tabButton = document.getElementById(tabId);
      var tabButtons = document.getElementsByClassName('tab_button');
      for (i = 0; i < tabButtons.length; i++) {
        tabButtons[i].className = tabButtons[i].className.replace(' active', '');
      }
      tabButton.className += ' active';
      window.statusTab = newTab;
      window.updateSidebar();
  };

  window.onDisplayContent = function() {
      window.updateSidebar();
  };

  /*
   * This function copied from the code for Infinite Space Battle Simulator
   *
   * quality - a number between max and min
   * qualityName - the name of the quality
   * max and min - numbers
   * colors - if true/1, will use some color scheme - green to yellow to red for high to low
   * */
  window.generateBar = function(quality, qualityName, max, min, colors) {
      var bar = document.createElement('div');
      bar.className = 'bar';
      var value = document.createElement('div');
      value.className = 'barValue';
      var width = (quality - min)/(max - min);
      if (width > 1) {
          width = 1;
      } else if (width < 0) {
          width = 0;
      }
      value.style.width = Math.round(width*100) + '%';
      if (colors) {
          value.style.backgroundColor = window.probToColor(width*100);
      }
      bar.textContent = qualityName + ': ' + quality;
      if (colors) {
          bar.textContent += '/' + max;
      }
      bar.appendChild(value);
      return bar;
  };


  window.justLoaded = true;
  window.statusTab = "status";
  window.dendryModifyUI = main;
  // i18n-zh:begin (simplified Chinese; generated hooks, see tools/i18n)
  (function() {
      var _loadEnglish = window.loadEnglish;
      var _loadGerman = window.loadGerman;
      window.loadEnglish = function() { _loadEnglish(); window.i18nZh.apply(false); };
      window.loadGerman = function() { _loadGerman(); window.i18nZh.restoreExtras(); };
      window.loadChinese = function() {
          ui.loadGame('game-zh.json');
          dendryUI.language = "zh-CN";
          localStorage[game.title + '_language'] = "zh-CN";
          window.i18nZh.apply(true);
      };
      var _updateSaveButtons = window.updateSaveButtons;
      window.updateSaveButtons = function() {
          var zh = window.dendryUI.language == "zh-CN";
          var zhSave = window.i18nZh.zh('save_button_save'), zhLoad = window.i18nZh.zh('save_button_load');
          if (zh) {
              for (var element of document.getElementsByClassName("save_button")) {
                  if (element.textContent == "Save" || element.textContent == "Speichern") {
                      element.textContent = zhSave;
                  } else if (element.textContent == "Load" || element.textContent == "Laden") {
                      element.textContent = zhLoad;
                  }
              }
          } else {
              _updateSaveButtons();
              // restore English when coming back from Chinese
              for (var element of document.getElementsByClassName("save_button")) {
                  if (element.textContent == zhSave) { element.textContent = "Save"; }
                  else if (element.textContent == zhLoad) { element.textContent = "Load"; }
              }
          }
          var infos = document.getElementsByClassName("save_info");
          var prefix = (window.dendryUI && window.dendryUI.save_prefix) ? window.dendryUI.save_prefix : null;
          for (var j = 0; j < infos.length; j++) {
              var slotId = infos[j].id ? infos[j].id.replace('save_info_', '') : null;
              var rawTs = (prefix && slotId && localStorage[prefix + '_' + slotId])
                  ? localStorage[prefix + '_timestamp_' + slotId]
                  : null;
              if (rawTs) {
                  infos[j].textContent = window.i18nZh.formatSaveInfo(rawTs, zh);
              } else {
                  infos[j].textContent = window.i18nZh.formatSaveInfo(infos[j].textContent, zh);
              }
          }
      };
      var _onDisplayContent = window.onDisplayContent;
      window.onDisplayContent = function() {
          if (_onDisplayContent) { _onDisplayContent(); }
          window.i18nZh.translateSceneChrome();
      };
      // Hook BrowserUserInterface methods directly: displayPinnedCards/Hand/Decks run AFTER
      // onDisplayContent in dendrynexus, and main.scene.dry sets Q.pinnedCardsDescription.
      var _dendryModifyUI = window.dendryModifyUI;
      window.dendryModifyUI = function(dendryUI) {
          var ret = _dendryModifyUI ? _dendryModifyUI(dendryUI) : undefined;
          ['displayPinnedCards', 'displayHand', 'displayDecks'].forEach(function(fn) {
              var orig = dendryUI[fn];
              if (orig) {
                  dendryUI[fn] = function() {
                      var r = orig.apply(this, arguments);
                      window.i18nZh.translateSceneChrome();
                      return r;
                  };
              }
          });
          var origGameOver = dendryUI.getGameOverMsg;
          if (origGameOver) {
              dendryUI.getGameOverMsg = function() {
                  return window.i18nZh.active ? window.i18nZh.zh('game_over_msg') : origGameOver.apply(this, arguments);
              };
          }
          var origPop = dendryUI.populateSaveSlots;
          if (origPop) {
              dendryUI.populateSaveSlots = function() {
                  var r = origPop.apply(this, arguments);
                  if (window.updateSaveButtons) { window.updateSaveButtons(); }
                  return r;
              };
          }
          return ret;
      };
      var _populateOptions = window.populateOptions;
      window.populateOptions = function() {
          _populateOptions();
          if (window.dendryUI.language == "zh-CN") { $('#chinese')[0].checked = true; }
      };
      var _attachedAudio = null;
      function refreshAudioDisplay(song) {
          var now_playing = document.getElementById('currently_playing');
          if (!now_playing) { return; }
          var uiRef = window.dendryUI;
          var audioEl = uiRef && uiRef.currentAudio;
          if (audioEl && audioEl !== _attachedAudio) {
              _attachedAudio = audioEl;
              audioEl.addEventListener('play', function() { refreshAudioDisplay(); });
              audioEl.addEventListener('loadedmetadata', function() { refreshAudioDisplay(); });
          }
          var raw = song || (audioEl && (audioEl.currentSrc || audioEl.src)) || (uiRef && uiRef.currentAudioURL) || '';
          now_playing.textContent = window.i18nZh.formatTrack(raw);
      }
      window.updateAudio = refreshAudioDisplay;
      var _showOptions = window.showOptions;
      window.showOptions = function() {
          _showOptions();
          refreshAudioDisplay();
      };
      var _dendryModifyUI_audio = window.dendryModifyUI;
      window.dendryModifyUI = function(dendryUI) {
          var r = _dendryModifyUI_audio ? _dendryModifyUI_audio(dendryUI) : undefined;
          if (dendryUI && dendryUI.audio && !dendryUI._i18nAudioWrapped) {
              var origAudio = dendryUI.audio;
              dendryUI._i18nAudioWrapped = true;
              dendryUI.audio = function() {
                  var res = origAudio.apply(this, arguments);
                  refreshAudioDisplay();
                  return res;
              };
          }
          return r;
      };
  }());
  // i18n-zh:end

  console.log("Modifying stats: see dendryUI.dendryEngine.state.qualities");

  window.increaseFontSize = function() {
        window.dendryUI.font_size += 0.1;
        var fs = window.dendryUI.font_size;
        var sidebar_fs = fs - 0.1;
        document.getElementById("content").setAttribute("style", "font-size: " + fs + "em;");
        document.getElementById("stats_sidebar").setAttribute("style", "font-size: " + sidebar_fs + "em;");
        document.getElementById('font_size_value').textContent = window.dendryUI.font_size.toFixed(1) + "em";
        window.dendryUI.saveSettings();
  }

  window.decreaseFontSize = function() {
        window.dendryUI.font_size -= 0.1;
        var fs = window.dendryUI.font_size;
        var sidebar_fs = fs - 0.1;
        document.getElementById("content").setAttribute("style", "font-size: " + fs + "em;");
        document.getElementById("stats_sidebar").setAttribute("style", "font-size: " + sidebar_fs + "em;");
        document.getElementById('font_size_value').textContent = window.dendryUI.font_size.toFixed(1) + "em";
        window.dendryUI.saveSettings();
  }

  window.onload = function() {
    window.dendryUI.loadSettings({show_portraits: false});
    if (localStorage[game.title + '_language']) {
        if (localStorage[game.title + '_language'] == "de") {
            window.loadGerman();
        } else if (localStorage[game.title + '_language'] == "zh-CN") { // i18n-zh
            window.loadChinese();
        }
    }
    if (window.dendryUI.dark_mode) {
        document.body.classList.add('dark-mode');
    }
    if (window.dendryUI.font_size != 1.1) {
        var fs = window.dendryUI.font_size;
        var sidebar_fs = fs - 0.1;
        document.getElementById("content").setAttribute("style", "font-size: " + fs + "em;");
        document.getElementById("stats_sidebar").setAttribute("style", "font-size: " + sidebar_fs + "em;");
    }
    document.getElementById('font_size_value').textContent = window.dendryUI.font_size.toFixed(1) + "em";
    window.pinnedCardsDescription = window.i18nZh.t('pinned_cards_description'); // i18n-zh
  };

}());
