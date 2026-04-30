# AMC Reporting Project

Ce projet automatise l'exécution de requêtes SQL sur Amazon Marketing Cloud (AMC) sur plusieurs instances (Annonceurs), puis télécharge les résultats et les intègre automatiquement dans Google BigQuery pour un usage ultérieur (comme la création de tableaux de bord dans Looker Studio).

## Table des matières
1. [Configuration des accès (Google & Amazon)](#1-configuration-des-accès-google--amazon)
2. [Gestion des Instances AMC](#2-gestion-des-instances-amc)
3. [Ajouter une nouvelle requête (Query)](#3-ajouter-une-nouvelle-requête-query)
4. [Exécuter les scripts](#4-exécuter-les-scripts)
5. [Création de la vue unifiée Looker Studio](#5-création-de-la-vue-unifiée-looker-studio)

---

## 1. Configuration des accès (Google & Amazon)

Pour que ce projet fonctionne avec vos propres comptes, vous devez modifier les clés et identifiants associés aux API d'Amazon et Google. Vous trouverez des marqueurs `# TODO: USER_CONFIG` dans le code pour repérer ces modifications.

### Secret Manager
Dans le fichier `src/config.py`, modifiez le dictionnaire `SECRET_NAMES` (ligne 55) pour utiliser les noms de vos propres secrets stockés dans Google Secret Manager :
* `CLIENT_ID` : L'ID client de votre API Amazon Ads.
* `CLIENT_SECRET` : Le secret client de votre API Amazon Ads.
* `REFRESH_TOKEN` : Le refresh token de votre API Amazon Ads.
* `SERVICE_ACCOUNT` : Le JSON contenant la clé de votre Service Account Google Cloud.
* `GOOGLE_CLIENT_ID` et `GOOGLE_CLIENT_SECRET` : (Si utilisation de l'authentification OAuth).

**N'oubliez pas** de modifier votre `PROJECT_ID` dans `src/config.py` à la ligne `90`.

### ID du projet Google Cloud et Fichier Sheets
Dans les fichiers `amc_report/run_all_instances.py` et `amc_report/run_all_dates.py` :
1. Mettez à jour `SHEET_ID` avec l'ID de votre Google Sheet contenant vos instances AMC.
2. Mettez à jour `BQ_PROJECT_ID` avec votre Project ID Google Cloud.

---

## 2. Gestion des Instances AMC

Le projet lit la liste des instances AMC sur lesquelles lancer les requêtes depuis un fichier Google Sheets. 
Si vous avez besoin d'ajouter ou modifier des instances, veuillez remplir et mettre à jour le fichier à ce lien : 
👉 [Lien vers le Google Sheets des instances AMC](https://docs.google.com/spreadsheets/d/13SaW1pSc35zVjtAZCuTn-heiOaLZ5PmmbOEEC_oy_Bw/edit?gid=282143144#gid=282143144)

---

## 3. Ajouter une nouvelle requête (Query)

Pour ajouter une nouvelle extraction SQL depuis AMC vers BigQuery, suivez ces 3 étapes obligatoires :

### Étape 1 : Créer le fichier SQL
Créez un nouveau fichier `.sql` dans le dossier `queries/`. Ce fichier doit contenir la requête SQL compatible AMC.

### Étape 2 : Créer le Dataset manuellement dans BigQuery
Dans la console de votre projet Google Cloud BigQuery :
1. Créez un nouveau **Dataset** (Exemple : `amc_mon_nouveau_rapport`).
2. Assurez-vous de **donner l'accès au compte de service** (service account) que vous utilisez pour qu'il puisse y écrire les tables. 

### Étape 3 : Mettre à jour `queries/query_datasets.py`
Ajoutez votre nouvelle requête dans le fichier `queries/query_datasets.py` afin que le script sache où envoyer les données :

```python
    "ma_nouvelle_requete.sql": {
        "dataset_id": "amc_mon_nouveau_rapport",
        # Optionnel: si vous avez des paramètres personnalisés ("custom parameters" dans AMC)
    }
```

---

## 4. Exécuter les scripts

Le projet contient deux scripts principaux d'exécution :

* **Lancer un seul jour (manuel) :**
  Modifiez la variable `RUN_DATE` dans `amc_report/run_all_instances.py` et lancez la commande :
  ```bash
  python amc_report/run_all_instances.py
  ```

* **Lancer une période de dates (rattrapage historique) :**
  Modifiez les variables `START_DATE` et `END_DATE` dans `amc_report/run_all_dates.py` et lancez :
  ```bash
  python amc_report/run_all_dates.py
  ```
  *(Le script exécutera les requêtes en boucle pour chaque jour compris dans l'intervalle).*

---

## 5. Création de la vue unifiée Looker Studio

Les données envoyées dans BigQuery sont séparées en plusieurs tables (une table par instance/requête). 
Pour faciliter l'utilisation des données dans un tableau de bord (Looker Studio), vous devez créer une **View** (Vue) consolidée regroupant toutes les instances dans BigQuery avec l'instruction `UNION ALL`.

### Exemple de requête de vue consolidée :
```sql
SELECT * FROM `votre_projet.amc_first_touch.amc_first_touch_*`

```
Une fois cette vue créée dans BigQuery, vous pourrez l'utiliser comme unique **Source de données** directement dans Looker Studio.
