# WeLock Smart Lock BLE — Intégration HACS pour Home Assistant & outils de diagnostic BLE

[![Sponsoriser sur GitHub](https://img.shields.io/badge/%E2%9D%A4%20Sponsoriser%20sur%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Faire un don via PayPal](https://img.shields.io/badge/%E2%9D%A4%20Faire%20un%20don-PayPal-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/welock-bluetooth?style=for-the-badge&color=blue)](https://github.com/Ebenhoeh80/welock-bluetooth/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.7+-41BDF5.svg?style=for-the-badge&logo=home-assistant)](https://www.home-assistant.io)
[![Languages](https://img.shields.io/badge/languages-DE%20%7C%20EN%20%7C%20ES%20%7C%20FR-success.svg?style=for-the-badge)](#-langues--languages)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg?style=for-the-badge)](LICENSE)

**🌍 Langue :** [🇬🇧 English](README.md) · [🇩🇪 Deutsch](README.de.md) · **🇫🇷 Français** · [🇪🇸 Español](README.es.md)

Une suite pour les **serrures de porte intelligentes WeLock** (p. ex. Touch41, SECBN51, PCB41, SECBREBL01) :

1. 🏠 **Intégration HACS pour Home Assistant** (`custom_components/welock_ble`) : déverrouillage par Bluetooth via la pile Bluetooth de Home Assistant (adaptateur local ou proxy Bluetooth ESPHome). Le cloud WeLock ne fournit que la commande de déverrouillage à usage unique. Comprend une configuration guidée, la détection Bluetooth ainsi que des capteurs de batterie, de signal et d'accessibilité.
2. 🔬 **Outils de diagnostic BLE et cloud** ([`tools/`](tools/README.md)) : utilitaires Python pour la recherche BLE, la lecture de la batterie et du challenge, l'inspection GATT, la connexion au cloud et les tests de déverrouillage.

---

## 📑 Contenu

- [Fonctionnement](#-fonctionnement)
- [Prérequis](#-prérequis)
- [Installation](#-installation)
- [Configuration dans Home Assistant](#-configuration-dans-home-assistant)
- [Entités](#-entités)
- [Options](#-options)
- [Déverrouillage hors ligne local](#-déverrouillage-hors-ligne-local)
- [Journal des accès (service)](#-journal-des-accès-service)
- [Autorisations cloud (service administrateur)](#-autorisations-cloud-service-administrateur)
- [Fonctionnement et comportement](#-fonctionnement-et-comportement)
- [Dépannage](#-dépannage)
- [Confidentialité et sécurité](#-confidentialité-et-sécurité)
- [Outils de diagnostic (`tools/`)](#-outils-de-diagnostic-tools)
- [Développement et tests](#-développement-et-tests)
- [Exemples Lovelace et automatisations](#-exemples-lovelace-et-automatisations)
- [Architecture du dépôt](#-architecture-du-dépôt)

---

## 🔐 Fonctionnement

Les cylindres WeLock sont pilotés localement via **Bluetooth Low Energy** (Nordic UART Service). La commande de déverrouillage est calculée par le **cloud WeLock** pour un challenge frais émis par la serrure :

```text
Home Assistant                          Serrure (BLE)              Cloud WeLock
     │  1. requête d'état 55 30 00…  ───────▶│                            │
     │◀─────── 55 30 <random> <batt>  ───────│                            │
     │  2. login + /Command/UnLock (deviceNumber, deviceName, random, batt) ─▶│
     │◀──────────────────────────── commande de 15 octets « U1… » ──────────────│
     │  3. écrire la commande  ─────────────▶│  le bouton s'enclenche ~10 s │
```

* Le cloud est contacté lors de la configuration, de la réauthentification, du déverrouillage et des consultations facultatives du journal ou des autorisations à la demande. Il n'y a **aucune interrogation périodique** du cloud.
* La joignabilité et la puissance du signal proviennent de la pile Bluetooth de Home Assistant ; le niveau de batterie est lu directement sur la serrure.
* Chaque commande de déverrouillage est liée au challenge d'un octet de la serrure (`randomFactor`), qui ne compte que **256** valeurs possibles : une commande interceptée peut donc refonctionner dès que la même valeur de challenge réapparaît — le trafic BLE n'est **pas** protégé contre le rejeu. Les commandes apprises sont en outre mises en cache localement dans le stockage de Home Assistant.

---

## 📋 Prérequis

### Pour l'intégration Home Assistant
* **Home Assistant 2025.7.0** ou plus récent, avec **HACS** ou un accès aux fichiers de `/config/custom_components/`.
* **Bluetooth à portée de la porte :** un adaptateur Bluetooth sur l'hôte HA ou un **proxy Bluetooth ESPHome** avec connexions actives (`bluetooth_proxy: active: true`). L'intégration a besoin d'un chemin *connectable* vers la serrure ; l'écoute passive ne suffit pas.
* **Compte WeLock :** l'adresse e-mail et le mot de passe de l'application WeLock (iOS/Android). Un identifiant client distinct ou une WiFiBox ne sont **pas** nécessaires.
* La serrure doit être configurée dans l'application WeLock. L'intégration lit le numéro de serrure (`deviceNumber`) et le module BLE (`ble[].deviceName`, `ble[].deviceMac`) depuis le compte.

### Pour les outils de diagnostic
* Python **3.10+**, un adaptateur Bluetooth 4.0 LE et le paquet `bleak` (`pip install -r tools/requirements-ble.txt`).
* Autorisations du système : Linux avec BlueZ (`rfkill list`, groupe `bluetooth`), macOS 12+ avec accès Bluetooth accordé au terminal, Windows 10 (1809+) ou 11 avec Bluetooth activé.

### Radio et matériel
* Visez **moins de 3–5 m** entre la serrure et l'adaptateur ou le proxy. Les portes métalliques, les ferrures et les murs épais atténuent fortement le 2,4 GHz.
* La serrure n'accepte **qu'une seule connexion BLE à la fois**. Si l'application WeLock est connectée au premier plan, elle refuse les connexions supplémentaires.
* Avec des piles faibles (< 20 %), le micrologiciel refuse souvent les commandes radio. Utilisez des piles AAA neuves.

---

## 📦 Installation

### Via HACS (recommandé)
1. Ouvrez **HACS** → **Intégrations** → **Explorer et télécharger des dépôts** (ou le bouton **+**).
2. Recherchez **WeLock Smart Lock BLE** → **Télécharger** → **redémarrez** Home Assistant.

Si l'intégration n'est pas encore proposée, ajoutez-la une fois comme dépôt personnalisé : **HACS** → menu à trois points → **Dépôts personnalisés**, URL `https://github.com/Ebenhoeh80/welock-bluetooth`, catégorie **Intégration**, puis reprenez l'étape 2.

### Manuellement
1. Téléchargez la [dernière version](https://github.com/Ebenhoeh80/welock-bluetooth/releases).
2. Copiez le dossier `custom_components/welock_ble` dans `/config/custom_components/welock_ble/`.
3. Redémarrez Home Assistant.

> ⚠️ **Mise à niveau depuis la 2.x :** le domaine de l'intégration est passé de `welock` à `welock_ble`, afin de ne plus écraser l'intégration WeLock cloud/WIFIBOX dans HACS. Supprimez l'ancienne entrée d'intégration (et l'ancien dossier `custom_components/welock`), puis ajoutez de nouveau **WeLock Smart Lock BLE**. Les identifiants d'entités et les services commencent désormais par `welock_ble` ; une table de commandes déjà apprise doit être réimportée avec `welock_ble.import_commands` si vous voulez continuer à utiliser le déverrouillage hors ligne.

---

## 🚀 Configuration dans Home Assistant

La configuration suit le parcours WeLock et **vérifie chaque étape avant de passer à la suivante**. Une entrée correspond à un module BLE d'une serrure. Pour plusieurs serrures, créez plusieurs entrées.

| Étape | Ce qui se passe | Condition pour continuer |
| :--- | :--- | :--- |
| **0. Démarrage** | HA détecte les modules `WeLock*` via Bluetooth et les affiche sous *Découverts*. Autre possibilité : **Paramètres → Appareils et services → Ajouter une intégration → WeLock Smart Lock BLE**. | – |
| **1. Connexion au cloud** | E-mail et mot de passe de l'application WeLock. ⚠️ La connexion **met fin aux autres sessions** du compte, par ex. celle de l'application. N'utilisez pas l'application pendant la configuration. | La connexion réussit et le compte contient au moins une serrure avec un module BLE. Pour la détection : le module trouvé appartient au compte. |
| **2. Choix de la serrure** | Liste issue du cloud : nom BLE, adresse MAC, numéro de serrure, batterie selon le cloud, et indication si HA a le module **à portée** en ce moment. Un module à portée est présélectionné. | Le module n'est pas encore configuré. |
| **3. Contrôle Bluetooth** | HA se connecte à la serrure et lit la batterie et le challenge (`55 30`). **Aucun déverrouillage n'est envoyé.** | Un adaptateur ou un proxy atteint la serrure **et** la serrure répond. Sinon, une erreur s'affiche et vous pouvez réessayer. |

Après l'étape 3, HA crée l'appareil avec toutes ses entités.

**Réauthentification :** si le cloud refuse plus tard le mot de passe (par ex. après un changement de mot de passe), HA lance automatiquement la réauthentification. Vous ne saisissez que le mot de passe. HA vérifie aussi que la serrure appartient toujours au compte.

---

## 🧩 Entités

| Entité | Type | Description |
| :--- | :--- | :--- |
| `lock.<name>` | Serrure | Déverrouillage via BLE + commande cloud. L'état est *supposé* (voir ci-dessous). Indisponible lorsqu'aucun adaptateur ou proxy n'atteint la serrure. |
| `sensor.<name>_battery` | Capteur (diagnostic) | Niveau de batterie en %, lu directement sur la serrure. Pour les TOUCAEBL51, il provient de l'octet 2 de la réponse d'état (comparé à la valeur du cloud dans le ticket #34). |
| `sensor.<name>_signal_strength` | Capteur (diagnostic, désactivé par défaut) | RSSI des dernières annonces Bluetooth, en dBm. |
| `binary_sensor.<name>_bluetooth_reachable` | Capteur binaire (diagnostic) | Actif tant qu'un adaptateur ou un proxy connectable voit la serrure. |
| `sensor.<name>_learned_offline_commands` | Capteur (diagnostic, désactivé par défaut) | Nombre de commandes de déverrouillage apprises localement (sur 256), avec le taux de couverture. Les commandes ne sont apprises que si le déverrouillage hors ligne est activé ou si une table est importée. Voir [Déverrouillage hors ligne local](#-déverrouillage-hors-ligne-local). |
| `switch.<name>_offline_unlock` | Interrupteur (configuration) | Active ou désactive le [déverrouillage hors ligne](#-déverrouillage-hors-ligne-local) avec effet immédiat ; le réglage est conservé après les redémarrages. Désactivé par défaut. |
| `sensor.<name>_unlocks_via_cloud` | Capteur | Nombre de déverrouillages dont la commande provient du cloud WeLock. Attributs : `confirmed`, `unconfirmed`, `failed`, `average_duration_ms`. |
| `sensor.<name>_unlocks_offline` | Capteur | Nombre de déverrouillages dont la commande provient du cache local (sans contact avec le cloud). Mêmes attributs. |
| `event.<name>_unlock_history` | Événement | Un événement par tentative de déverrouillage (`unlock_cloud`, `unlock_offline`, `unlock_failed`) avec chemin, résultat, durée et valeur du challenge. Apparaît dans le journal de bord et dans l'historique. |
| `sensor.<name>_last_unlock_attempt` | Capteur (diagnostic) | Date de la dernière tentative de déverrouillage ; les attributs contiennent son résultat et les dix tentatives les plus récentes. |
| `sensor.<name>_connection_quality` | Capteur (diagnostic) | Qualité de l'accès de Home Assistant à la serrure : `good`, `fair`, `poor` ou `unknown` tant que trois tentatives n'ont pas eu lieu. Évaluée sur les dix dernières tentatives (durée de connexion, échecs) et la puissance du signal ; les attributs donnent les détails et une suggestion (rapprocher l'adaptateur ou le proxy Bluetooth lorsque le signal est faible). Voir [Déverrouillages lents ou en échec](#-dépannage). |
| `sensor.<name>_last_access` | Capteur (diagnostic, désactivé par défaut) | Dernière entrée du journal des accès (qui, quand, comment). Reste `unknown` tant que le service `welock_ble.fetch_access_log` n'a pas été exécuté une fois ; les dernières entrées récupérées sont conservées après les redémarrages. |

Les identifiants d'entités exacts dépendent du nom BLE et de la langue de HA.

Le diagnostic **Dernière lecture de la batterie** indique l'ancienneté de la dernière lecture
exploitable acceptée par l'intégration. L'attribut `source` du capteur de batterie vaut
`bluetooth` après une lecture. La valeur est conservée si une lecture échoue ou ne peut être
décodée ; elle n'est pas mesurée en direct et peut être ancienne. La valeur et la date sont
inconnues après un rechargement de l'intégration ou un redémarrage de HA. Les lectures suivent
la planification existante ou une tentative de déverrouillage ; ce diagnostic n'ajoute aucune
connexion BLE ni connexion au cloud. Sur le parcours expérimental de l'application, la batterie
n'est enregistrée que lorsque la réponse au challenge est également disponible.

### Indications de réparation et services

- **Problèmes de réparation** (Paramètres → Système → Réparations) apparaissent lorsque la serrure est restée hors de portée Bluetooth pendant plus de 6 heures, lorsque sa batterie est inférieure à 20 % (ils disparaissent au-delà de 25 %), et lorsque la connexion est nettement mauvaise (au moins cinq tentatives avec un temps de connexion médian de 15 s ou plus, ou deux échecs). Ils disparaissent d'eux-mêmes lorsque la condition cesse.
- **`welock_ble.clear_commands`** oublie toutes les commandes de déverrouillage enregistrées. La table se remplit à nouveau à partir des réponses du cloud tant que le déverrouillage hors ligne est activé (ou après un import explicite) ; d'ici là, le déverrouillage hors ligne n'a rien à utiliser.

---

## ⚙️ Options

**Paramètres → Appareils et services → WeLock → Configurer**

| Option | Par défaut | Plage | Signification |
| :--- | :---: | :---: | :--- |
| Afficher comme déverrouillée pendant | 10 s | 3–60 s | Durée pendant laquelle la serrure affiche « déverrouillée » après un déverrouillage. Elle repasse ensuite à « verrouillée ». |
| Lire la batterie par Bluetooth toutes les | 24 h | 0–168 h | Lecture périodique de l'état en BLE. `0` = uniquement lors du déverrouillage (ménage la batterie de la serrure). |
| Vérifier l'accessibilité Bluetooth toutes les | 60 s | 10–600 s | Fréquence de mise à jour de l'accessibilité et du RSSI à partir du cache Bluetooth de HA. Ne génère **aucun** trafic radio. |
| Constituer et utiliser le cache local de commandes | désactivé | activé/désactivé | **Appris et vérifié sur une seule serrure (45 sur 45), désactivé par défaut.** Déverrouille localement, sans cloud, lorsque la valeur du challenge est déjà connue. Également disponible sous forme d'entité interrupteur. Voir ci-dessous. |

---

## 🔓 Déverrouillage hors ligne local

La commande de déverrouillage du cloud dépend **uniquement de l'octet `randomFactor`** du challenge BLE (et non du niveau de batterie ni de la clé BLE). Il existe donc au plus **256 commandes distinctes** par serrure. Tant que l'option de déverrouillage hors ligne est activée, l'intégration **apprend** chaque commande renvoyée par le cloud et la stocke par entrée de configuration. Lorsque l'option est désactivée, aucune commande n'est apprise ni stockée.

* La table ne se remplit **que lorsque l'option est activée** (ou lors d'un import explicite). Les déverrouillages hors ligne n'exigent alors aucune requête cloud ; les valeurs inconnues sont toujours envoyées au cloud et apprises à partir de sa réponse. Le capteur *Commandes hors ligne apprises* indique la progression (x/256).
* Lorsque l'option est activée, une valeur de challenge **connue** reçoit une réponse **locale, sans connexion au cloud** — plus rapide, et sans déconnecter l'application WeLock.
* Une commande enregistrée est **identique octet pour octet** à celle que renverrait le cloud (aucune charge utile générée localement) et elle est revalidée avant chaque utilisation.

* **Interrupteur :** `switch.<name>_offline_unlock` active ou désactive la fonction à tout moment, depuis l'interface ou une automatisation. Le changement prend effet immédiatement (sans rechargement), est conservé après les redémarrages et correspond au même réglage que l'option de la boîte de dialogue *Configurer* de l'intégration.
* **Statistiques et historique :** chaque déverrouillage effectué via Home Assistant est enregistré avec le chemin qui a fourni la commande (`cloud` ou `offline`), le résultat et la durée. Les compteurs et les 100 dernières tentatives survivent aux redémarrages et apparaissent dans les capteurs *Déverrouillages via le cloud* et *Déverrouillages hors ligne*, dans l'entité événement *Historique des déverrouillages* (journal de bord) et dans le téléchargement des diagnostics. *Confirmé* signifie que la serrure a répondu à la commande par une notification ; *non confirmé* signifie que la commande a été écrite mais qu'aucune réponse n'a été reçue (la serrure n'en envoie pas toujours une) ; *échec* signifie une erreur avant ou pendant l'écriture.
* **Filet de sécurité :** si l'écriture d'une commande **enregistrée** échoue, cette commande est retirée du cache ; le prochain déverrouillage pour cette valeur de challenge interroge à nouveau le cloud.

### Importer une table de commandes

Si vous disposez déjà des commandes de votre serrure (un fichier JSON avec `device_number` et une `table` associant randomFactor `"0"`..`"255"` à des commandes, tel qu'écrit par `tools/welock_offline_oracle.py --harvest`), vous n'avez pas besoin d'attendre que l'intégration les ait apprises une à une :

1. Copiez le fichier dans le dossier de configuration de Home Assistant, par exemple sous le nom `welock-oracle-table.json` (l'add-on Éditeur de fichiers ou Samba conviennent).
2. **Outils de développement → Actions → WeLock : importer la table de commandes**, indiquez le nom du fichier (la valeur par défaut est `welock-oracle-table.json`) et exécutez l'action. La réponse affiche `added`, `unchanged`, `conflicts` et `known`.
3. Activez l'interrupteur *Déverrouillage hors ligne* lorsque vous voulez utiliser les commandes.

Le fichier est entièrement vérifié avant tout enregistrement : un format incorrect, une commande invalide ou la table d'une autre serrure (le `device_number` doit correspondre à la serrure) le fait rejeter. Une commande déjà enregistrée n'est jamais écrasée ; si le fichier diffère d'une commande apprise du cloud, le randomFactor est indiqué sous `conflicts` et la commande apprise est conservée. Le service n'active pas le déverrouillage hors ligne et n'écrit rien sur la serrure.

> ⚠️ Une table de commandes est **sensible du point de vue de la sécurité** : combinée à la portée Bluetooth, elle peut suffire à déverrouiller votre porte si la serrure accepte de nouveau les commandes. Gardez le fichier privé, ne le versionnez ni ne le partagez jamais, et supprimez-le du dossier de configuration après l'import si vous n'en avez plus besoin.

### Tester le déverrouillage hors ligne sur votre propre serrure

Pour vérifier (et documenter) que le déverrouillage hors ligne fonctionne réellement, effectuez une série de déverrouillages et relevez les compteurs :

1. Activez l'interrupteur et contrôlez `learned_commands` sur l'interrupteur. Chaque réponse du cloud à une valeur de challenge inconnue est désormais apprise, de sorte que la table se remplit avec le temps. Vous pouvez aussi importer une table (voir ci-dessus).
2. Déverrouillez la porte plusieurs fois, à au moins 12 s d'intervalle, et notez à chaque fois, à l'œil, si le cylindre a bien libéré.
3. Comparez *Déverrouillages hors ligne* avec vos notes : `confirmed` + `unconfirmed` correspond à ce qui a été envoyé à la serrure ; votre observation fait référence. Les valeurs de challenge pas encore enregistrées sont traitées par le cloud et apparaissent à la place sous *Déverrouillages via le cloud*.
4. Pour prouver que **le cloud n'est pas nécessaire**, bloquez l'accès Internet de Home Assistant (ou de l'hôte du cloud WeLock) et répétez l'étape 2. Les déverrouillages hors ligne continuent d'être comptés ; les événements `unlock_failed` avec `path: cloud` montrent que le cloud est injoignable.
5. Optionnel : exécutez ensuite `welock_ble.fetch_access_log`. Le journal propre à la serrure devrait lister les mêmes déverrouillages (cela déconnecte une fois l'application WeLock).

> ✅ **Vérifié sur la serrure du mainteneur (2026-11-20) :** dans une série de 30 déverrouillages hors ligne, chacun avec une commande de la table locale et sans requête cloud, le cylindre a libéré la porte à chaque fois (contrôle à l'œil), et la serrure a confirmé tous les déverrouillages (45 déverrouillages hors ligne comptés au total, aucun échec). Il ne s'agit que d'une serrure avec un micrologiciel. Un test avec le cloud bloqué reste à documenter. L'option reste **désactivée** par défaut et le cloud reste le chemin par défaut ; activez-la une fois testée sur votre propre serrure (voir ci-dessus).

> 📚 **Fonctionnement :** une brève description de l'échange Bluetooth et de la requête cloud se trouve dans [`docs/PROTOCOL.md`](docs/PROTOCOL.md) (Deutsch : [`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)).

## 📜 Journal des accès (service)

Le service **`welock_ble.fetch_access_log`** récupère le journal des accès (qui, quand, par quelle méthode) depuis le cloud et l'écrit dans le capteur *Dernier accès* (les attributs incluent les entrées les plus récentes).

Le capteur affiche donc « inconnu » tant que vous n'avez pas exécuté le service une fois. Il n'est jamais actualisé de lui-même, mais les dernières entrées récupérées sont **restaurées après un redémarrage ou un rechargement**. Exécutez à nouveau le service chaque fois que vous voulez des données fraîches, par exemple depuis un script ou une automatisation que vous déclenchez vous-même.

> ⚠️ Chaque récupération **déconnecte les autres sessions du compte** (par ex. l'application WeLock), car une connexion au cloud est nécessaire. Elle n'est donc chargée **que sur demande**, et non automatiquement. Le numéro de téléphone figurant dans l'enregistrement brut n'est volontairement **pas** conservé.

Sélectionnez un appareil avec `device_id` ; sans sélection, **toutes** les serrures chargées sont consultées comme auparavant (une connexion par serrure). `page_no` (1 par défaut, 1–1000) et `page_size` (20 par défaut, 1–100) demandent une page par appel. La page 1 commence un nouvel instantané ; les pages suivantes peuvent être ajoutées. Au plus 100 entrées sont stockées par configuration, dédupliquées seulement par `id` valide ; les entrées sans ID restent distinctes. Le capteur en montre au plus 20. `last_attempt`, `last_success` (UTC, toute page), `last_error` (classe d'exception ou null) et `source` indiquent les données anciennes ou les erreurs ; la date des anciens états restaurés est inconnue.

L'événement de bus HA `welock_ble_access` est distinct des tentatives de déverrouillage HA. La première récupération réussie de la page 1 établit une référence sans événement. Ensuite, seules les ID inédites **avant une ID commune avec la référence** sur la page 1 déclenchent un événement. Les ID absentes ou dupliquées, l'absence de recouvrement, les pages anciennes et les ID hors de la fenêtre limitée peuvent empêcher la détection. Des ID cloud typées, stables et uniques et l'ordre du plus récent au plus ancien sont supposés ; ce n'est pas un audit complet ni une livraison garantie exactement une fois. La référence est enregistrée avant l'émission : une interruption peut perdre des événements. Champs : `config_entry_id`, `source`, `time`, `method`, `method_detail`, `success`, `position` ; sans nom, téléphone ni ID. `method` conserve `local`/`app`/`unknown`. L'application classe l'état 1 comme `FP1`, également exposé en `method_detail: fingerprint` ; c'est une classification de l'application, pas une preuve physique indépendante. Les codes inconnus ne sont pas devinés.

Les noms et les heures sont sensibles : le stockage local limité et, si le capteur est activé, l'historique HA peuvent les conserver. Limitez l'accès et la durée de conservation ; supprimer la configuration efface le stockage de l'intégration, pas l'historique HA. Aucun appel cloud automatique n'est ajouté.

---

## 🔐 Autorisations cloud (service administrateur)

Un administrateur peut exécuter `welock_ble.fetch_permissions` dans Outils de développement → Actions et sélectionner exactement un appareil WeLock configuré. La réponse contient `cloud_permissions` avec les champs sélectionnés `nickname`, `account`, `role_id` numérique, `begin_time` et `end_time` (les champs absents valent `null`). La signification des rôles et des périodes de validité n'est pas entièrement établie et n'est pas interprétée. La réponse cloud peut être incomplète ; une liste vide ne décrit que la liste renvoyée. `local_profiles` vaut toujours `null` (inconnu), ce qui ne prouve pas l'absence d'utilisateurs locaux, empreintes, codes PIN ou cartes. Les formats non pris en charge ou incorrects produisent une erreur plutôt qu'une liste vide.

La consultation est en lecture seule et jamais automatique. Chaque appel se connecte et peut déconnecter l'application WeLock ou d'autres sessions. Le service ne crée ni capteur, ni état d'entité, ni historique Recorder ; la réponse contient des données personnelles visibles par l'appelant. Les traces d'automatisation HA, scripts, notifications ou autres consommateurs peuvent néanmoins les conserver ou les divulguer : évitez de les copier dans des états, journaux, notifications ou tout autre stockage persistant.

---

## 🔄 Fonctionnement et comportement

* **Le déverrouillage via le cloud déconnecte l'application WeLock.** Une nouvelle connexion au cloud est alors nécessaire pour obtenir la commande — une propriété du cloud WeLock. En cas de correspondance dans le [cache local de commandes](#-déverrouillage-hors-ligne-local), la connexion au cloud (et donc la déconnexion) est évitée.
* **Au moins 12 s entre deux déverrouillages.** Le bouton reste enclenché pendant 10 s et la serrure n'accepte aucune autre commande pendant ce temps ; une tentative antérieure est rejetée avec un message.
* **État supposé :** la serrure ne signale pas son état. Le cylindre enclenche le bouton extérieur pendant 10 s (mesuré), puis se reverrouille mécaniquement de lui-même. « Verrouiller » dans HA ne fait que réinitialiser l'affichage.
* **Sans portée Bluetooth,** la serrure est *indisponible*. Le cloud seul ne peut pas déverrouiller.
* Tous les accès BLE à une même serrure sont sérialisés afin que les lectures de batterie et les déverrouillages n'entrent pas en collision.

### Combien de temps le cylindre reste-t-il libre ?

Sur la serrure du mainteneur, le bouton extérieur reste enclenché pendant **10 secondes** après l'arrivée de la commande de déverrouillage, puis se reverrouille mécaniquement de lui-même (la serrure ne signale aucun état ; cette valeur a été établie par essai : à 10 s, le bouton tournait encore). C'est pourquoi *Afficher comme déverrouillée pendant* vaut 10 s par défaut, et pourquoi la serrure n'accepte **aucune seconde commande** pendant ce temps (voir le minimum de 12 s entre deux déverrouillages ci-dessus). *Afficher comme déverrouillée pendant* ne règle que la durée pendant laquelle Home Assistant *affiche* « déverrouillée » ; cela ne modifie pas la serrure.

D'autres modèles de serrure ou d'autres micrologiciels peuvent différer. Pour vérifier le vôtre : déverrouillez via Home Assistant, lancez un chronomètre dès que la porte passe à *déverrouillée*, puis essayez de tourner le cylindre après 5, 10 et 15 s (un déverrouillage neuf pour chaque essai, au moins 12 s d'intervalle). Réglez ensuite *Afficher comme déverrouillée pendant* un peu en dessous du moment où cela ne fonctionne plus.

L'événement *Historique des déverrouillages* et le capteur *Dernière tentative de déverrouillage* enregistrent le moment où la commande a été écrite, ce qui aide à comparer le timing de plusieurs tentatives.

---

## 🩺 Dépannage

| Message / symptôme | Cause et solution |
| :--- | :--- |
| *Déverrouillages lents ou en échec* | La serrure n'émet qu'environ toutes les 3 s, et un signal faible oblige Home Assistant à attendre davantage d'annonces ; la connexion prend donc de 3 à 20 s ou plus. Lors des tests, un adaptateur à 20 cm de la serrure s'est connecté en 7 s en moyenne ; à 50 cm avec un signal faible, il a fallu environ 17 s. Rapprochez autant que possible l'adaptateur Bluetooth ou le proxy Bluetooth ESPHome de la serrure (et éloignez-le du métal et des ports USB 3) ; voir le capteur *Qualité de connexion*. `tools/welock_bench.py` mesure cela depuis un PC. |
| *Adresse e-mail ou mot de passe incorrect* | Vérifiez les identifiants de l'application WeLock. Contrôlez avec les [outils](#-outils-de-diagnostic-tools) : `tools/run_cloud_login.*`. |
| *Aucune serrure avec module Bluetooth trouvée dans ce compte* | La serrure n'est pas configurée dans l'application, ou elle n'a pas de module BLE. |
| *La serrure découverte n'appartient pas à ce compte WeLock* | La détection a trouvé un module étranger ou affecté autrement. Connectez-vous avec le bon compte ou lancez la configuration manuellement. |
| *Aucun adaptateur ou proxy Bluetooth n'atteint la serrure* | Rapprochez le proxy de la porte, réglez `active: true` sur le proxy ESPHome, fermez l'application (une seule connexion BLE à la fois). |
| *La serrure n'a pas répondu à la requête d'état* | Réveillez la serrure (touchez le bouton), vérifiez les piles, réessayez. |
| Serrure *indisponible* en permanence | Vérifiez le capteur binaire « Bluetooth accessible ». HA ne voit pas la serrure ; causes comme ci-dessus. |
| *Veuillez patienter … s* | Le blocage de 12 secondes entre deux déverrouillages est encore actif. |

**Journaux de débogage** (`configuration.yaml`) :
```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```
Les **diagnostics** (Appareil → Télécharger les diagnostics) ne contiennent ni le compte ni le mot de passe.

---

## 🔌 Appareils pris en charge et fonctions

| Appareil | Pris en charge |
| :--- | :--- |
| Serrure intelligente WeLock avec module Bluetooth (nom BLE `WeLock*`) | oui, une entrée par serrure |
| Serrures WeLock sans module Bluetooth | non |
| Serrures d'autres marques | non |

**Fonctions :** déverrouillage (BLE, avec la commande du cloud WeLock ou, en option, de la table locale), affichage de l'état « déverrouillée » pendant le délai de reverrouillage, niveau de batterie, accessibilité et qualité de la connexion, puissance du signal, statistiques et historique des déverrouillages, journal des accès et autorisations cloud en lecture seule (services). **Non pris en charge :** le verrouillage depuis Home Assistant (la serrure se reverrouille d'elle-même), la modification des réglages de la serrure, la gestion des utilisateurs ou des clés, les serrures d'autres fabricants.

## 🔄 Mise à jour des données

Home Assistant ne maintient pas de connexion Bluetooth permanente (cela viderait la batterie). La serrure est lue à la demande et selon un planning : batterie toutes les 24 heures par défaut et contrôle de l'accessibilité toutes les 60 secondes (ce dernier n'utilise que le cache Bluetooth et ne génère aucun trafic radio ; voir [Options](#-options)). Un déverrouillage se connecte, lit le challenge de la serrure, demande la commande au cloud (ou utilise celle enregistrée), l'envoie puis se déconnecte. Le cloud WeLock est sollicité pour le déverrouillage, la configuration, la réauthentification et les services facultatifs de journal des accès et d'autorisations à la demande.

## ⚠️ Limitations connues

- L'état de la serrure est *supposé* : la serrure ne signale pas si elle est ouverte. Après un déverrouillage, l'entité affiche donc *déverrouillée* pendant la durée configurée (10 s par défaut, le temps pendant lequel le bouton reste enclenché), puis *verrouillée*.
- Le déverrouillage nécessite un adaptateur Bluetooth ou un proxy Bluetooth ESPHome à quelques mètres ; un signal faible est la cause habituelle des déverrouillages lents (voir [Dépannage](#-dépannage)).
- Chaque connexion au cloud met fin aux autres sessions du compte (par exemple l'application WeLock).
- Le déverrouillage hors ligne n'a été vérifié que sur une seule serrure (un micrologiciel) et ne fonctionne que pour les valeurs de challenge que l'intégration a apprises.
- TOUCAEBL51 garde le déverrouillage bloqué pour le cadre d’état de 19 octets `55 30`. Aucun cache local n’est utilisé ; le cadre complet peut être envoyé comme `randomFactorData` uniquement pour les captures et corrélations. Aucun déverrouillage matériel TOUCAEBL51 n’est confirmé.

## 🗑️ Suppression

**Paramètres → Appareils et services → WeLock Smart Lock BLE → ⋮ → Supprimer.** La serrure, ses entités et la table de commandes enregistrée de cette entrée sont supprimées de Home Assistant. Rien n'est modifié sur la serrure. Supprimez ensuite l'intégration dans HACS si vous le souhaitez, et changez votre mot de passe WeLock si vous l'avez communiqué lors du débogage.

---

## 🛡 Confidentialité et sécurité

* L'adresse e-mail et le mot de passe ne sont conservés que dans l'entrée de configuration de Home Assistant. Le jeton cloud n'est gardé qu'en mémoire et supprimé après chaque requête.
* Les journaux et les messages d'erreur ne contiennent ni mot de passe ni jeton. Les diagnostics masquent le compte et le mot de passe.
* La communication avec le cloud passe exclusivement par HTTPS vers `clientapi.welock.com.cn`, sans redirections.
* Les commandes de déverrouillage apprises (jusqu'à 256) sont stockées dans `.storage` et figurent donc dans chaque sauvegarde de Home Assistant. Quiconque les possède et se trouve à portée Bluetooth de la serrure peut l'ouvrir : chiffrez vos sauvegardes et supprimez le fichier d'import `welock-oracle-table.json` après l'import. Détails dans le [modèle de menace](SECURITY.md#threat-model) (en anglais).
* Signalez les failles de sécurité de manière confidentielle, voir [SECURITY.md](SECURITY.md).

---

## 🛠 Outils de diagnostic (`tools/`)

Pour l'analyse et le dépannage en dehors de Home Assistant :

```bash
pip install -r tools/requirements-ble.txt

./tools/welock_tools.sh                    # Menu interactif (Windows : .\tools\welock_tools.ps1)
./tools/run_ble_scan.sh                    # Rechercher appareils BLE et serrures
./tools/run_ble_battery.sh "AA:BB:CC:..."  # Lire la batterie et le challenge
./tools/run_ble_probe.sh --address "AA:BB:..." --connect
./tools/run_cloud_login.sh                 # Vérifier le compte cloud et les appareils
./tools/run_command_probe.sh               # Challenge + commande cloud, sans déverrouiller
./tools/run_unlock.sh                      # Test de déverrouillage autorisé
```

Chaque `.sh` a un `.ps1` portant le même nom pour Windows. Tous les paramètres, les détails du protocole et les procédures figurent dans [**tools/README.md**](tools/README.md).

**Analyse pour les propriétaires de nouveaux modèles :** [`tools/welock_owner_analysis.py`](tools/welock_owner_analysis.py) lit votre serrure et écrit un seul fichier JSON, que vous pouvez envoyer avec le formulaire d'issue. Commencez par `--explain` pour voir toutes les étapes. Guide (en anglais) : [docs/OWNER_ANALYSIS.md](docs/OWNER_ANALYSIS.md).

---

## 🧪 Développement et tests

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .\.venv\Scripts\Activate.ps1
pip install pytest aiohttp ruff black
pytest                       # Tests unitaires ; le test en direct est ignoré
ruff check custom_components/ tools/ tests/
black --check custom_components/ tools/ tests/
```

### Test de fumée facultatif en direct contre le vrai cloud
`tests/test_live_smoke.py` (marqueur `live`) vérifie **en lecture seule** la connexion au cloud et la liste des serrures, et éventuellement le cache Bluetooth de HA. Les chemins d'écriture et de déverrouillage BLE sont activement bloqués dans le test. Il ne tourne **jamais en CI** et seulement avec un accord explicite :

```powershell
# Définir les variables uniquement dans le shell courant – ne créez pas de fichier .env !
$env:WELOCK_LIVE_TEST = "1"
$env:WELOCK_USER      = "<account>"
$env:WELOCK_PASSWORD  = Read-Host -MaskAsPlainText "WELOCK password"
# facultatif : $env:WELOCK_LOCK_ID, $env:WELOCK_HA_BT_CACHE = "<config>\.storage\bluetooth.remote_scanners"
pytest -m live -s
Remove-Item Env:WELOCK_PASSWORD
```

⚠️ La connexion met fin à la session de l'application WeLock. N'utilisez pas l'application pendant le test. La sortie ne contient ni mot de passe ni jeton.

Vous trouverez d'autres remarques dans [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 💡 Exemples Lovelace et automatisations

### Carte tuile
```yaml
type: tile
entity: lock.welock_front_door
name: Porte d'entrée
features:
  - type: lock-commands
```

### Avertissement de batterie faible (< 20 %)
```yaml
alias: "WeLock : batterie faible"
triggers:
  - trigger: numeric_state
    entity_id: sensor.welock_front_door_battery
    below: 20
actions:
  - action: notify.notify
    data:
      title: "⚠️ Batterie WeLock presque vide"
      message: "Niveau de batterie : {{ states('sensor.welock_front_door_battery') }} %. Remplacez les piles AAA."
mode: single
```

### Ouvrir la porte d'entrée avec un tag NFC
```yaml
alias: "WeLock : déverrouiller la porte d'entrée via NFC"
triggers:
  - trigger: tag
    tag_id: front-door-nfc
actions:
  - action: lock.unlock
    target:
      entity_id: lock.welock_front_door
mode: single
```

> Chaque déverrouillage déconnecte l'application WeLock, et il faut au moins 12 s entre deux déverrouillages.

---

## 🌍 Langues / Languages

Installation, options et entités sont localisées : 🇩🇪 Deutsch · 🇬🇧 English · 🇪🇸 Español · 🇫🇷 Français.

La documentation du projet est disponible en **[English](README.md)**, **[Deutsch](README.de.md)**, **[Français](README.fr.md)** et **[Español](README.es.md)**.

Notes techniques : [architecture (EN)](docs/ARCHITECTURE.md) · [API (EN)](docs/API.md) · [operations (EN)](docs/OPERATIONS.md) ·
[protocole (EN)](docs/PROTOCOL.md) · [ingénierie (EN)](docs/ENGINEERING.md) ·
[changelog (EN)](CHANGELOG.md) · [Deutsch](README.de.md).

---

## 🏗 Architecture du dépôt

```text
welock-bluetooth/
├── custom_components/welock_ble/      # Intégration HACS pour Home Assistant
│   ├── __init__.py                # Configuration et déchargement
│   ├── manifest.json              # Manifeste, avec détecteur Bluetooth "WeLock*"
│   ├── config_flow.py             # Configuration : détection → connexion → choix → contrôle BLE ; réauthentification ; options
│   ├── api.py                     # Client du cloud WeLock (connexion, liste des appareils, commande de déverrouillage)
│   ├── ble.py                     # Transport BLE via le Bluetooth de HA (challenge, écriture de la commande)
│   ├── protocol.py                # UUID Nordic UART, formats d'état et de commande (sans E/S)
│   ├── coordinator.py             # Accessibilité, RSSI, batterie ; sérialise les accès BLE
│   ├── entity.py                  # Informations communes de l'appareil
│   ├── lock.py                    # Entité serrure (état supposé, affichage du reverrouillage automatique)
│   ├── sensor.py                  # Batterie, puissance du signal
│   ├── binary_sensor.py           # Bluetooth accessible
│   ├── diagnostics.py             # Diagnostics (masqués)
│   ├── strings.json               # Textes de base (EN)
│   └── translations/              # de, en, es, fr
├── docs/                          # Notes de protocole et d'ingénierie (EN/DE)
├── tools/                         # Outils de diagnostic BLE et cloud (voir tools/README.md)
├── tests/                         # Tests unitaires + test de fumée en direct facultatif (marqueur "live")
├── src/, index.html, package.json # Application web d'accompagnement (AI Studio)
├── hacs.json · info.md            # Métadonnées HACS et description de la boutique
├── CHANGELOG.md · CHANGELOG.de.md · CONTRIBUTING.md · SECURITY.md
└── LICENSE                        # MIT
```

---

## 🗺️ Feuille de route et idées

Prévu et à l'étude — **mettez un 👍 sur ce qui compte pour vous**, et proposez vos propres idées :

- 🔜 Actualisation automatique facultative du journal des accès après chaque déverrouillage
- 💡 Connexion anticipée à votre arrivée (attente plus courte pour un déverrouillage)
- 💡 Guide pour un proxy Bluetooth près de la porte
- ✅ Déverrouillage hors ligne vérifié sur une vraie serrure (2.3.0)

➡️ Toutes les idées et votes : **[Discussions → Ideas](https://github.com/Ebenhoeh80/welock-bluetooth/discussions/categories/ideas)**

---

## 📄 Licence

MIT © 2026 Daniel Ebenhöh — voir [LICENSE](LICENSE).

---

## ❤️ Soutenir ce projet

<div align="center">

**Je développe et entretiens cette intégration pendant mon temps libre et je prends en charge les frais courants — mon temps, l'électricité, ainsi que les outils de développement et le matériel informatique que j'utilise — de ma poche.**

Si elle vous fait gagner du temps ou vous évite des soucis, un petit pourboire volontaire aide à faire vivre le projet. Chaque contribution, même modeste, est extrêmement appréciée. Merci ! 🙏

Le parrainage est volontaire et n'ouvre droit à aucun support, aucune fonctionnalité ni aucun délai de réponse.

  <img src="https://img.shields.io/badge/%E2%9D%A4%20Sponsoriser%20sur%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsoriser sur GitHub" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Faire%20un%20don-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Faire un don via PayPal" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>
