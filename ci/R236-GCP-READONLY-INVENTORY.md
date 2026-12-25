# Google Cloud — inventaire de compte et projets en lecture seule

## Règles

Budget Trader Pro 2.0 : **0 EUR/mois**. Cette procédure ne crée aucun projet, n'active aucune API, ne lie aucun compte de facturation, ne crée aucune VM, aucun disque, aucune identité de service et aucune clé KMS.

Ne jamais exécuter `gcloud projects create`, `gcloud billing projects link`, `gcloud services enable`, `gcloud compute instances create`, `gcloud iam service-accounts keys create` ou `gcloud kms keys create` pendant cet inventaire.

Ne jamais transmettre un mot de passe, un jeton, une clé de compte de service, un fichier JSON de credentials, une clé privée ou une sortie contenant des secrets.

## A. Vérification visuelle dans la console

1. Ouvrir https://console.cloud.google.com/ et se connecter.
2. Ouvrir le sélecteur de projet en haut de la page.
3. Vérifier si un projet existe déjà. Ne pas cliquer sur « Nouveau projet ».
4. Si un projet existe, relever localement son **Project ID** (pas seulement son nom d'affichage).
5. Dans le menu, ouvrir **Compute Engine → VM instances**. Vérifier si une VM existe déjà. Ne pas cliquer sur « Create instance ».
6. Ouvrir **Billing → My projects** uniquement pour constater l'état d'association de facturation. Ne pas associer de compte, ne pas activer un essai et ne pas modifier le mode de paiement.
7. Si la console propose d'activer la facturation ou une API, fermer cette proposition et s'arrêter.

Un compte Google Cloud peut exister sans projet, sans VM et sans environnement Trader Pro. L'absence de VM n'est pas une erreur.

## B. Inventaire avec gcloud (optionnel)

Depuis un terminal local où Google Cloud CLI est déjà installé et configuré, les commandes suivantes sont des lectures. Ne pas installer la CLI ni changer la configuration juste pour cette étape.

```bash
gcloud version
gcloud auth list --filter=status:ACTIVE --format='table(account,status)'
gcloud config list --format='text(core.account,core.project)'
gcloud projects list --format='table(projectId,name,lifecycleState)'
```

Si un Project ID existe, définir une variable locale (elle n'est pas secrète) :

```bash
PROJECT_ID='ID_EXACT_DU_PROJET'
gcloud billing projects describe "$PROJECT_ID" \
  --format='yaml(projectId,billingEnabled)'
gcloud compute instances list --project="$PROJECT_ID" \
  --format='table(name,zone,status,machineType)'
gcloud compute disks list --project="$PROJECT_ID" \
  --format='table(name,zone,sizeGb,type,status)'
gcloud iam service-accounts list --project="$PROJECT_ID" \
  --format='table(email,disabled,displayName)'
gcloud services list --enabled --project="$PROJECT_ID" \
  --format='value(config.name)'
```

Les commandes listent uniquement les métadonnées des projets, de la facturation, des VM, des disques, des comptes de service et des API déjà activées. Elles ne révèlent aucune clé privée. Ne pas exécuter `gcloud iam service-accounts keys list` ni télécharger de clé.

Si une commande retourne « permission denied », « billing account not found » ou « API not enabled », ne pas tenter de corriger : conserver le message d'erreur et s'arrêter. Ne pas activer d'API pour faire fonctionner l'inventaire.

## C. Informations à communiquer pour poursuivre

Partager uniquement :
- projet existant : oui/non ;
- Project ID, éventuellement masqué partiellement si souhaité ;
- VM existante : oui/non ;
- OS et statut de la VM si elle existe ;
- `billingEnabled: true/false` (ne pas partager l'identifiant du compte de facturation) ;
- API Compute Engine / Cloud KMS déjà activées : oui/non ;
- erreurs d'autorisation, après retrait des identifiants et noms sensibles.

Ne pas partager les adresses IP publiques, sorties complètes IAM, journaux, fichiers de credentials ou identifiants de facturation.

## Décision de coût

La compatibilité technique du KMS n'autorise pas son activation. Le rapport R235 indique que l'usage direct de Cloud KMS par l'application ne peut pas être présumé couvert par le quota gratuit Autokey. En conséquence, ne pas créer de clé KMS ni activer la facturation dans le cadre du budget de 0 EUR.

Le choix d'un hébergement Google Cloud pour l'application elle-même est une décision distincte. Aucune VM gratuite permanente n'est garantie : avant toute création, vérifier le prix courant de la région, du type de machine, des disques, des adresses IP, du réseau et des sauvegardes. Tant que le coût total n'est pas démontré à 0 EUR, ne rien créer.
