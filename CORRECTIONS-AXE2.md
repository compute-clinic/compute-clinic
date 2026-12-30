# Corrections de l'Axe 2

Branche `axe2-implementation`, partie de la version des aînés (`cb807a5`).
Chemins relatifs au dossier `Fultang-Core/`.

## 1. Routes de l'interface

J'ai corrigé les chemins d'API écrits en dur dans 55 fichiers de l'interface : ils sont maintenant tous dans un seul fichier de routes.

- **Ajouté** : `Frontend/src/constants/apiRoutes.js`
- **Modifiés** :
  - `Frontend/src/GlobalComponents/` : `ChatWindow.jsx`, `MedicalStaffList.jsx`
  - `Frontend/src/Pages/AdminViews/` : `AddHospitalRoomModal.jsx`, `EditDrugInfosModal.jsx`, `EditExamInfosModal.jsx`, `EditMedicalStaffInfosModal.jsx`
  - `Frontend/src/Pages/Authentication/ForgottenPassword.jsx`
  - `Frontend/src/Pages/ComptaMatiere/Components/` : `AddAccountModal.jsx`, `BalanceSheet.jsx`, `IncomeStatement.jsx`
  - `Frontend/src/Pages/Doctor/ConsultationPage.jsx`
  - `Frontend/src/Pages/Nurse/` : `NurseAppointments.jsx`, `NurseAssignRoomModal.jsx`, `NurseHospitalizations.jsx`
  - `Frontend/src/Pages/Receptionist/` : `Appointments.jsx`, `ConvertRdvToVisitModal.jsx`, `CreateVisitModal.jsx`, `FinalizeHospitalizationModal.jsx`, `HospitalizedPatients.jsx`, `Receptionist.jsx`, `ScheduleAppointmentModal.jsx`, `ViewPatientDetailsModal.jsx`
  - `Frontend/src/Pages/Specialist/SpecialistConsultationPage.jsx`
  - `Frontend/src/Utils/` : `Provider.jsx`, `axiosInstance.js`, `axiosInstanceAccountant.js`, `axiosInstanceCompta.js`, `gatewayUrls.js`, `setupAuthRefresh.js`
  - `Frontend/src/hooks/useLaboratoryData.js`
  - `Frontend/src/services/` : `accountantApi.js`, `adminActivationApi.js`, `caissierApi.js`, `chambresApi.js`, `comptabiliteMatiereApi.js`, `demandeServiceApi.js`, `directorApi.js`, `doctorApi.js`, `dossiersApi.js`, `infrastructureApi.js`, `laboratoryApi.js`, `medecinsApi.js`, `medicalDossierApi.js`, `nurseApi.js`, `observationsApi.js`, `patientHistoryApi.js`, `patientRegistrationApi.js`, `patientTraceApi.js`, `patientsApi.js`, `personnelApi.js`, `pharmacistApi.js`, `platformAdminApi.js`, `prescriptionsApi.js`, `prestationsApi.js`, `primesApi.js`, `quittancesApi.js`, `rendezVousApi.js`, `servicesApi.js`, `sessionsApi.js`, `tenantConfigApi.js`, `visiteApi.js`

## 2. Accents et communication entre services

J'ai corrigé l'erreur 500 de la passerelle quand un prénom ou un service contient un accent.

J'ai corrigé les appels entre services : un fichier de routes et un seul client par service, qui transmet toujours l'établissement et l'utilisateur.

J'ai corrigé les valeurs inventées quand le personnel ne répond pas (« Médecin 3fa2b1c0 », service « Chirurgie » par défaut).

J'ai corrigé l'écriture en base pendant l'affichage d'un examen.

J'ai corrigé l'export vers l'agent clinique : il envoie sa clé, et il est limité à l'établissement de l'utilisateur.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/core/interne/` : `__init__.py`, `client.py`, `entetes.py`, `routes.py`
  - `backend/Medical-Monitoring/backend/core/tests_interne.py`
  - `backend/api-gateway/tests/test_entetes_accents.py`
  - `backend/fultang-compta-financiere/apps/integration/routes.py`
- **Modifiés** :
  - `backend/api-gateway/app/main.py`
  - `backend/Medical-Monitoring/backend/core/authentication.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `personnel_names.py`, `scope.py`, `serializers.py`, `signals.py`
  - `backend/Medical-Monitoring/backend/patient/views.py`
  - `backend/clinical-agent/main.py`
  - `backend/fultang-compta-financiere/apps/integration/medical_client.py`
  - `backend/fultang-compta-financiere/config/authentication.py`
  - `Frontend/src/Pages/Receptionist/FinalizeHospitalizationModal.jsx`

## 3. Réglages par établissement (proposition de l'Axe 1)

J'ai corrigé les règles figées dans le code (ordre caisse/infirmier, 24 h, urgences, sortie). Ce sont maintenant des réglages par établissement, et chaque visite garde les réglages en vigueur à son ouverture.

- **Ajoutés** :
  - `backend/tenant-service/tenants/` : `parametres_catalogue.py`, `parametres.py`, `tests_parametres.py`, `migrations/0013_configuration_parametres.py`
  - `backend/Medical-Monitoring/backend/core/interne/parametres.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0018_visite_reglages.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_reglages_etablissement.py`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `models.py`, `views.py`
  - `backend/Medical-Monitoring/backend/core/interne/routes.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/visit.py`, `scope.py`, `serializers.py`, `views.py`

## 4. Paiement de la visite

J'ai corrigé la chaîne de paiement : c'est le serveur qui débloque la visite après la quittance, avec une table d'envoi qui réessaie en cas de coupure.

J'ai corrigé le cas du patient qui paie consultation et examen ensemble : sa visite restait bloquée.

J'ai corrigé le déblocage d'une visite par n'importe quel utilisateur : seule la caisse peut le faire.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `views_interne.py`, `migrations/0019_visite_quittance.py`, `tests/test_paiement_serveur.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/message_sortant.py`, `migrations/0004_quittance_visite_message_sortant.py`, `management/__init__.py`, `management/commands/__init__.py`, `management/commands/relayer_messages.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `relais.py`, `tests_relais.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/core/urls.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/visit.py`, `views.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/__init__.py`, `models/quittance.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/routes.py`
  - `Frontend/src/Pages/Cashier/PatientInvoiceModal.jsx`
  - `Frontend/src/services/visiteApi.js`

## 5. Identifiants à la place des noms

J'ai corrigé le poste « comptable » affiché « Comptable Matière » : le libellé vient maintenant du service du personnel.

J'ai corrigé les doubles rendez-vous : un même médecin ne peut plus avoir deux rendez-vous sur le même créneau.

J'ai corrigé le caissier jamais enregistré sur la quittance.

J'ai corrigé la prolongation de session : le nom et le service de l'agent sont relus, et un compte supprimé ou suspendu est refusé.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/patient_informations/` : `migrations/0010_rendezvous_personnel_id.py`, `tests/endpoint_appointments/test_creneau_protege.py`
  - `backend/fultang-compta-financiere/apps/caisse/migrations/0005_quittance_caissier_uuid.py`
  - `backend/api-gateway/tests/test_refresh_relit_agent.py`
- **Modifiés** :
  - `backend/service-personnel/service_personnel/api/` : `views.py`, `urls.py`
  - `backend/Medical-Monitoring/backend/patient_informations/` : `models.py`, `serializers.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/api-gateway/app/main.py`
  - `Frontend/src/Utils/personnelUtils.js`
  - `Frontend/src/Pages/Receptionist/ScheduleAppointmentModal.jsx`
  - `Frontend/src/Pages/Nurse/NurseAppointments.jsx`

## 6. Caisse et lits

J'ai corrigé la caisse qui ne voyait que les 10 premiers patients.

J'ai corrigé les tarifs gardés en mémoire, qui étaient communs à tous les établissements : chaque établissement a maintenant les siens.

J'ai corrigé l'urgence jamais facturée : la consultation reste due après les soins.

J'ai corrigé la redirection de patient, qui répondait « succès » sans rien faire.

J'ai corrigé l'affectation de lit, qui échouait toujours (identifiant de salle).

J'ai corrigé l'attribution d'un même lit à deux patients.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `migrations/0020_hospitalisation_room_id_texte.py`, `tests/test_lits.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_caisse_lectures.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/hospitalization.py`, `views.py`
  - `backend/fultang-compta-financiere/apps/integration/medical_client.py`
  - `backend/fultang-compta-financiere/apps/caisse/views/caissier_views.py`

## 7. Visite et dossier uniques

J'ai corrigé la possibilité d'ouvrir deux visites en même temps pour un même patient.

J'ai corrigé la création d'un second dossier pour la même personne.

J'ai corrigé les tests, qui tournaient « sans établissement » : ils tournent maintenant dans un établissement de test.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/` : `contexte.py`, `test_visite_unique.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/serializers.py`
  - `backend/Medical-Monitoring/backend/patient/serializers.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/` : `test_lits.py`, `test_paiement_serveur.py`, `test_reglages_etablissement.py`
  - `backend/Medical-Monitoring/backend/patient_informations/tests/endpoint_appointments/test_creneau_protege.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_relais.py`
  - `Frontend/src/Pages/Receptionist/CreateVisitModal.jsx`
  - `Frontend/src/Utils/formatApiError.js`

## 8. Tout agent appartient à un établissement

J'ai corrigé la possibilité d'avoir un agent sans établissement : la base de données le refuse maintenant (colonne `tenant_id` obligatoire).

J'ai corrigé les comptes de l'hôpital Fultang, qui n'appartenaient à aucun établissement : ils sont rattachés à l'hôpital principal, avec ses bases existantes, sans aucune copie de données.

J'ai corrigé la connexion sans établissement : une adresse sans sous-domaine (localhost, démonstration) mène à l'hôpital principal ; une connexion, une création d'agent, un dépôt de papier ou une demande de service sans établissement sont refusés.

J'ai corrigé la migration des rendez-vous, qui échouait sur une vraie base PostgreSQL.

J'ai corrigé les tests du personnel qui supposaient encore un agent sans établissement.

- **Ajoutés** :
  - `rattacher_hopital_principal.sh`
  - `backend/tenant-service/tenants/` : `hopital_principal.py`, `management/__init__.py`, `management/commands/__init__.py`, `management/commands/rattacher_hopital_principal.py`
  - `backend/service-personnel/service_personnel/api/migrations/0012_etablissement_obligatoire.py`
  - `backend/api-gateway/tests/test_etablissement_par_defaut.py`
- **Modifiés** :
  - `backend/docker-compose.yml`
  - `backend/api-gateway/app/` : `config.py`, `main.py`, `tenant/resolver.py`
  - `backend/service-personnel/service_personnel/` : `service_personnel/settings.py`, `api/models.py`, `api/views.py`, `api/serializers.py`, `api/demande_service_views.py`, `api/tests.py`, `seed_data.py`, `seed_admin_only.py`
  - `backend/Medical-Monitoring/backend/patient_informations/migrations/0010_rendezvous_personnel_id.py`

## 9. Parcours patient : paiement par acte, sortie, ordre caisse/infirmier

J'ai corrigé la réalisation d'un examen et la remise d'un médicament sans paiement : le laboratoire et la pharmacie attendent le paiement à la caisse, sauf urgence selon le réglage de l'établissement.

J'ai corrigé la double délivrance d'un même médicament.

J'ai corrigé la sortie du patient : ce qui reste dû est toujours annoncé, et la sortie n'est refusée que si l'établissement l'exige (réglage « sortie.solde_exige »).

J'ai corrigé la fin de consultation : le médecin termine les soins, puis la visite attend la sortie à l'accueil.

J'ai corrigé l'infirmier qui travaillait avant la caisse : il attend le paiement quand l'établissement fait passer la caisse d'abord.

J'ai corrigé le « passer sans caisse » hors urgence et les hospitalisations en double pour une même visite.

J'ai corrigé un ancien test de résultat d'examen qui ne passait que par accident.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0021_paiement_par_acte_soins_termines.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_paiement_par_acte.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/consultation.py`, `models/examination.py`, `models/visit.py`, `views.py`, `views_interne.py`, `serializers.py`
  - `backend/Medical-Monitoring/backend/core/urls.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/endpoint_consultations/test_exam_results.py`

## 10. Caisse : actes payés, médicaments, caisse de la veille

J'ai corrigé le calcul de ce que doit le patient : un acte n'est payé que si une quittance le nomme, au lieu d'une comparaison des totaux qui faisait passer « payé » un examen jamais encaissé.

J'ai corrigé la confirmation des paiements au suivi médical : la quittance nomme ses actes (visite, examens, médicaments) et le serveur les marque payés par la table d'envoi ; la visite payée est déduite de ces actes.

J'ai corrigé l'oubli des médicaments à la caisse : ils sont facturés au prix de la pharmacie, avec un avertissement quand le stock est insuffisant.

J'ai corrigé l'encaissement sur une caisse de la veille non clôturée, et le solde théorique qui ne comptait que le jour d'ouverture.

J'ai corrigé la liste des impayés, qui rechargeait tout le suivi médical pour chaque patient.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/caisse/migrations/0006_quittance_prestations.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_actes_payes.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `models/caisse_journaliere.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `relais.py`, `routes.py`

## 11. Transactions de la comptabilité financière

J'ai corrigé les transactions ouvertes sur la mauvaise base : la création d'une quittance, d'un bon de commande ou d'un ordre de paiement tombait en erreur 500 dès qu'un établissement avait sa propre connexion, et le message de paiement n'était pas protégé par la même transaction que la validation.

- **Ajouté** : `backend/fultang-compta-financiere/config/tenant_routing/transactions.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/sorties/` : `models/demande_achat.py`, `models/facture.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/relais.py`

## 12. Écrans de la caisse

J'ai corrigé l'écran de facturation : chaque acte dû est coché (consultation, examen, médicament, payables séparément), le montant est celui des actes cochés, et la quittance envoie la liste des actes payés au lieu que l'écran débloque lui-même la visite.

J'ai corrigé l'affichage de l'état des actes (à payer, payé, sans frais, indisponible), l'avertissement de caisse non clôturée, et le faux « Aucun impayé » affiché pendant le chargement.

- **Modifiés** :
  - `Frontend/src/Pages/Cashier/` : `PatientInvoiceModal.jsx`, `Cashier.jsx`, `PatientBillingPanel.jsx`, `PatientsList.jsx`, `components/CaisseContextBanner.jsx`

## 13. Laboratoire et pharmacie

J'ai corrigé la baisse du stock à la délivrance : c'est le serveur qui vérifie le stock, enregistre la vente et le fait baisser avant d'enregistrer la délivrance ; avant, c'était l'écran du pharmacien, et une page fermée entre les deux laissait partir le médicament sans baisse de stock.

J'ai corrigé la délivrance d'un médicament absent du catalogue ou en stock insuffisant, refusée avec un message clair ; un produit apporté par la famille ne sort pas du stock (réglage « produits.fournis_par »).

J'ai corrigé les écrans du pharmacien : médicament payé, urgence ou à envoyer à la caisse ; bouton de délivrance bloqué tant que ce n'est pas payé ; allergies lues à la bonne adresse et alerte en cas de conflit ; stock lu dans la comptabilité matière.

J'ai corrigé les écrans du laboratoire : la page de réception des prélèvements est enfin accessible ; un examen non payé n'est pas « en cours » ; erreurs lisibles.

- **Ajoutés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/views/vente_pharmacie.py`
  - `Frontend/src/Utils/pharmacieStock.js`, `Frontend/src/Utils/allergies.js`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/urls.py`
  - `backend/Medical-Monitoring/backend/core/interne/routes.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/views.py`, `tests/test_paiement_par_acte.py`
  - `Frontend/src/Pages/Pharmacist/` : `PharmacistDelivery.jsx`, `PharmacistPrescriptions.jsx`
  - `Frontend/src/Pages/Laboratory/` : `LaboratoryAnalyse.jsx`, `LaboratoryNavLink.js`, `LaboratoryReception.jsx`, `LaboratoryResults.jsx`
  - `Frontend/src/hooks/useLaboratoryData.js`, `Frontend/src/Router/AppRouter.jsx`
  - `Frontend/src/services/pharmacistApi.js`, `Frontend/src/constants/apiRoutes.js`

## 14. Accueil, infirmier, médecin et dossier patient

J'ai corrigé l'accueil, qui n'avait plus ni la prise de rendez-vous ni la liste des visites en cours : la page « Visites en cours » montre l'étape de chaque patient et permet d'enregistrer sa sortie, avec le reste dû annoncé ; le généraliste est proposé pour un rendez-vous.

J'ai corrigé la recherche d'un patient par téléphone (avec ou sans espaces, avec ou sans +237).

J'ai corrigé la date de naissance : facultative pour un patient d'urgence sans pièce, au lieu d'une date fictive du 01/01/1900 (« 126 ans »).

J'ai corrigé les constantes vitales : la tension « 12/8 » est acceptée, et chaque valeur impossible est signalée avec un message clair.

J'ai corrigé les allergies lues par la pharmacie, et l'historique des visites du patient chez le médecin, qui manquait au-delà de la première page.

J'ai corrigé les écrans de l'infirmier, du médecin et du spécialiste (fin des soins, examens payés, dossier, lits) selon nos corrections du 28/11.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/patient/migrations/0006_date_naissance_facultative.py`
  - `Frontend/src/Pages/Receptionist/VisitesEnCours.jsx`
  - `Frontend/src/Utils/antecedents.js`, `Frontend/src/Utils/constantesVitales.js`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/patient/` : `models/patient.py`, `views.py`
  - `backend/Medical-Monitoring/backend/patient_informations/` : `serializers.py`, `views.py`, `vital_thresholds.py`
  - `Frontend/src/Pages/Receptionist/` : `Appointments.jsx`, `ConvertRdvToVisitModal.jsx`, `CreateVisitModal.jsx`, `ScheduleAppointmentModal.jsx`, `receptionistNavLink.js`
  - `Frontend/src/Pages/Nurse/` : `ConfirmSaveParameters.jsx`, `ConsultationHistory.jsx`, `NurseAssignRoomModal.jsx`, `NurseHospitalizations.jsx`, `PatientManagement.jsx`, `PatientParameters.jsx`
  - `Frontend/src/Pages/Doctor/` : `ConsultationPage.jsx`, `DoctorComponents/ExamPrescriptionForm.jsx`, `DoctorComponents/ExamResults.jsx`, `DoctorPatientMedicalFolder.jsx`
  - `Frontend/src/Pages/Specialist/` : `SpecialistConsultationPage.jsx`, `SpecialistPatientDossier.jsx`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/Utils/` : `compute.js`, `formatApiError.js` ; `Frontend/src/services/` : `doctorApi.js`, `nurseApi.js`, `patientRegistrationApi.js`
  - `Frontend/src/constants/apiRoutes.js`

## 15. Nom du patient chez le médecin

J'ai corrigé « Inconnu » à la place du nom du patient dans les rendez-vous du médecin : sans visite ouverte dans son service, le médecin n'a pas encore accès au dossier complet ; l'écran affiche maintenant l'identité fournie avec le rendez-vous.

- **Modifié** : `Frontend/src/services/doctorApi.js`

## 16. Données de démonstration sur une base neuve

J'ai corrigé le chargement des données de démonstration, qui échouait sur une machine neuve faute d'établissement : la compta matière, la compta financière et les infrastructures chargent maintenant leurs données dans la base de l'hôpital principal.

J'ai corrigé une migration de la compta matière, qui écrivait dans la base par défaut au lieu de la base en cours de migration.

J'ai corrigé le stock de départ des produits de démonstration : il était saisi directement et le recalcul du stock l'effaçait ; il passe maintenant par une livraison d'ouverture, et le recalcul ne trouve plus rien à corriger.

- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/management/commands/` : `seed_demo_matiere.py`, `recompute_stock.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/migrations/0004_rapport_materiel_code_materiel_lignelivraison.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/management/commands/seed_demo.py`
  - `backend/Gestion-Infrastructures/seed_infrastructure.py`

## 17. Écran des réglages de l'établissement

J'ai ajouté l'écran « Réglages » pour l'administrateur et le directeur de l'établissement : chaque réglage est affiché avec son libellé, son explication et sa valeur par défaut ; un enregistrement exige un motif, se confirme et crée une nouvelle version ; l'historique montre qui a changé quoi, quand et pourquoi.

J'ai corrigé l'enregistrement d'une version identique à celle en vigueur : il est refusé au lieu de créer une version vide.

J'ai corrigé l'affichage des réglages qu'aucun service n'applique encore (garant, assurance, remises, caution) : ils sont montrés comme « pas encore pris en compte » et ne peuvent pas être modifiés, au lieu de laisser croire qu'ils ont un effet.

- **Ajouté** : `Frontend/src/Pages/AdminViews/AdminReglagesPage.jsx`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `parametres.py`, `parametres_catalogue.py`, `views.py`, `tests_parametres.py`
  - `Frontend/src/services/tenantConfigApi.js`, `Frontend/src/constants/apiRoutes.js`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/Pages/AdminViews/newAdminNavLink.js`, `Frontend/src/Pages/Director/DirectorNavLink.js`

## 18. Talla rangé parmi les caissiers

J'ai corrigé le compte de démonstration de Paul Talla : il est caissier mais était enregistré comme comptable financier, et son rôle était corrigé à la main par son adresse e-mail à trois endroits. Il est maintenant dans la table des caissiers, avec le même identifiant (ses quittances et sa caisse restent à son nom), et le rôle vient toujours de la table du poste, jamais de l'adresse.

J'ai corrigé le changement de poste au chargement des comptes : il garde l'identifiant de l'agent au lieu de le supprimer puis le recréer, et il se fait d'un seul bloc (l'ancienne fiche ne disparaît que si la nouvelle est créée).

- **Modifiés** :
  - `backend/service-personnel/service_personnel/seed_data.py`, `backend/service-personnel/service_personnel/api/views.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/audit_helper.py`
  - `Frontend/src/Utils/Provider.jsx`

## 19. Réglages du document de l'Axe 1

J'ai repris le catalogue complet du document de l'Axe 1 (« analyse des workflows », tableau 3) : 41 réglages en 7 domaines, avec les valeurs par défaut observées sur le terrain. Ceux qu'aucun service n'applique encore sont signalés à l'écran ; leur valeur est enregistrée et prendra effet quand le service concerné les lira.

J'ai corrigé les droits sur les réglages selon la section 5.1 : l'administrateur de la plateforme règle l'établissement à sa création, l'administrateur de l'établissement en exploitation ; le directeur consulte les réglages et leur historique sans les modifier.

J'ai ajouté le troisième niveau de réglage (section 5.1) : des valeurs propres à un service ou à un médecin, gardées dans chaque version.

J'ai ajouté les quatre modèles d'établissement de la section 5.2 (hôpital public, hôpital privé, clinique, petit hôpital ou centre de santé), que l'administrateur de la plateforme peut dupliquer et adapter, et l'étape « Fonctionnement » de l'assistant de création (section 5.3).

J'ai ajouté les vérifications de cohérence de la section 5.4 à l'enregistrement, le journal de chaque modification (section 5.5) et l'invalidation du cache des réglages au service médical (section 6).

J'ai corrigé la validité d'une consultation payée (socle n° 6) : elle se règle en jours (0 : chaque visite est payée) et, à son retour, le patient dont la consultation est encore valable ne repasse pas par la caisse, dans la portée réglée (même médecin, même service ou tout l'établissement).

J'ai gardé le fonctionnement en place de l'hôpital principal par une version explicite, pour que les nouveaux défauts ne le changent pas sans décision.

- **Ajoutés** :
  - `backend/tenant-service/tenants/migrations/0014_parametres_surcharges_et_modeles.py`, `0015_modeles_et_reglages_hopital_principal.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0022_visite_consultation_reprise.py`
  - `Frontend/src/GlobalComponents/Reglages/` : `ChampReglage.jsx`, `ReglagesFormulaire.jsx`, `SurchargesEditeur.jsx`, `HistoriqueReglages.jsx`, `reglagesOutils.js`
  - `Frontend/src/Pages/PlatformAdmin/CreateTenant/StepFonctionnement.jsx`
  - `Frontend/src/Pages/PlatformAdmin/Establishments/ReglagesConfigSection.jsx`
  - `Frontend/src/Pages/PlatformAdmin/Modeles/ModelesEtablissementPage.jsx`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `parametres_catalogue.py`, `parametres.py`, `models.py`, `views.py`, `serializers.py`, `urls.py`, `tests_parametres.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `core/views.py`, `core/urls.py`, `medical_workflow/models/visit.py`, `medical_workflow/views.py`, `medical_workflow/tests/test_reglages_etablissement.py`, `medical_workflow/tests/test_paiement_par_acte.py`
  - `Frontend/src/Pages/AdminViews/AdminReglagesPage.jsx`
  - `Frontend/src/Pages/PlatformAdmin/` : `CreateTenant/CreateTenantWizard.jsx`, `Establishments/configCategories.js`, `platformAdminNavLink.js`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/platformAdminApi.js`, `Frontend/src/services/tenantConfigApi.js`

## 20. Administrateur de la plateforme sur une adresse sans sous-domaine

J'ai corrigé une erreur que j'avais introduite avec l'hôpital principal par défaut : sur une adresse sans sous-domaine, le jeton de l'administrateur de la plateforme, qui n'appartient à aucun établissement, était refusé, et le back-office de la plateforme (liste des établissements comprise) ne fonctionnait plus. L'établissement par défaut ne s'applique plus à lui ; un vrai sous-domaine d'établissement reste contrôlé.

- **Modifiés** : `backend/api-gateway/app/tenant/resolver.py`, `backend/api-gateway/app/main.py`, `backend/api-gateway/tests/test_etablissement_par_defaut.py`

## 21. Réglages de l'Axe 1, lot 1 : parcours et résultats

J'ai fait agir six réglages du document de l'Axe 1 qui ne dépendaient d'aucune réponse de terrain :

J'ai corrigé la prise des paramètres : selon le réglage (toujours, jamais, selon le médecin, ou selon le type de consultation, sans paramètres chez le spécialiste), une visite peut aller du paiement directement au médecin ; en urgence, les paramètres sont toujours pris.

J'ai ajouté les jours de consultation et le rendez-vous obligatoire, médecin par médecin : l'accueil ne peut pas orienter un patient vers un médecin un jour où il ne consulte pas, ni sans rendez-vous du jour quand ce médecin l'exige, et on ne peut pas lui prendre de rendez-vous un jour sans consultation. L'urgence passe toujours.

J'ai fait appliquer par la caisse le réglage de l'entretien aux urgences : s'il n'est pas facturé, la consultation d'urgence est à 0.

J'ai ajouté la remise des résultats au patient au laboratoire, avec un bon imprimé : elle suit le réglage de l'établissement (au laboratoire, sur reçu, ou par le médecin) et la refuse pour un patient hospitalisé ou aux urgences quand l'établissement réserve ses résultats au médecin.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/regles_parcours.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0023_visite_parametres_dispenses.py`, `0024_examen_remise_au_patient.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_regles_parcours.py`, `test_remise_resultats.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/models/examination.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/personnel_names.py`, `patient_informations/serializers.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_actes_payes.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/Pages/Laboratory/LaboratoryHistory.jsx`, `Frontend/src/hooks/useLaboratoryData.js`, `Frontend/src/services/laboratoryApi.js`, `Frontend/src/constants/apiRoutes.js`

## 22. Réglages de l'Axe 1, lot 2 : caisse

J'ai fait agir cinq réglages de caisse du document de l'Axe 1 :

J'ai corrigé l'assurance : un établissement qui ne la pratique pas refuse le paiement par assurance, et la caisse ne propose plus ce mode de paiement.

J'ai ajouté le carnet (« dossier malade ») vendu à l'inscription : il est dû à la caisse à la première visite du patient.

J'ai ajouté la facturation à l'unité des actes infirmiers (pansements…), au prix de la prestation du même nom ou de type Soins ; sans prix défini, l'acte est signalé « tarif à définir » au lieu d'un prix inventé. Un soin se rattache à la visite en cours du patient. L'hôpital principal garde ses soins non facturés.

J'ai ajouté le paiement différé des examens : le laboratoire peut faire l'examen avant son paiement, qui reste dû.

J'ai ajouté le prix de la journée d'hospitalisation selon la catégorie de la chambre ; sans grille, le forfait actuel reste appliqué.

J'ai corrigé le reste dû d'une visite (sortie) : il compte aussi le carnet et les soins facturés.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/integration/reglages.py`, `apps/integration/tests_reglages_caisse.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0025_carnet_et_soins_factures.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/tenant-service/tenants/migrations/0016_hopital_principal_soins_non_factures.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/` : `apps/integration/medical_client.py`, `apps/integration/routes.py`, `apps/caisse/views/__init__.py`, `apps/caisse/serializers/__init__.py`, `config/views.py`, `config/urls.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/models/hospitalization.py`, `medical_workflow/views.py`, `medical_workflow/views_interne.py`, `medical_workflow/serializers.py`, `patient/views.py`
  - `backend/tenant-service/tenants/` : `parametres.py`, `parametres_catalogue.py`
  - `Frontend/src/Pages/Cashier/PatientInvoiceModal.jsx`

## 23. Réglages de l'Axe 1, lot 3 : accueil

J'ai corrigé l'encaissement : la caisse ne contrôlait aucun rôle, n'importe quel agent connecté (médecin, infirmier…) pouvait créer une quittance ou ouvrir la caisse. Seuls le caissier, le comptable financier et l'administrateur encaissent ; l'accueil aussi quand l'établissement le fait encaisser (réglage « point d'encaissement »).

J'ai ajouté la page « Encaissement » de l'accueil, visible seulement quand l'accueil encaisse : caisse du jour (ouverture, clôture) et encaissement des patients, avec la même fenêtre que la caisse. Une entrée de menu peut désormais dépendre d'un réglage de l'établissement.

J'ai ajouté le ticket numéroté du jour : donné à l'ouverture de la visite (hors urgence), affiché à l'accueil et à la caisse, qui sert dans l'ordre des tickets.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0026_visite_ticket.py`
  - `backend/fultang-compta-financiere/apps/caisse/tests_qui_encaisse.py`
  - `Frontend/src/Pages/Receptionist/Encaissement.jsx`
- **Modifiés** :
  - `backend/fultang-compta-financiere/` : `config/permissions.py`, `apps/caisse/views/__init__.py`, `apps/integration/medical_client.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/GlobalComponents/DashBoard.jsx`, `Frontend/src/Pages/Receptionist/` : `receptionistNavLink.js`, `CreateVisitModal.jsx`, `VisitesEnCours.jsx`, `Frontend/src/Pages/Cashier/PatientsList.jsx`, `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`

## 24. Hospitalisation facturée jusqu'à la sortie

J'ai corrigé la facturation du séjour : quand le médecin demandait la sortie, l'hospitalisation passait « en cours de sortie » et disparaissait de la caisse, si bien que la sortie financière était validée et le patient partait sans payer son séjour. Le séjour est maintenant facturé jusqu'à la sortie comprise, compté dans le reste dû de la visite, et la sortie financière est refusée tant qu'il n'est pas payé quand l'établissement exige le solde.

- **Ajouté** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0027_hospitalisation_paiement.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/hospitalization.py`, `views.py`, `views_interne.py`, `serializers.py`, `tests/test_reglages_caisse.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`

## 25. Orientation vers un spécialiste suivie jusqu'à l'accueil

J'ai corrigé l'orientation vers un spécialiste : le médecin l'enregistrait, mais aucun écran ne la lisait. L'accueil voit maintenant, dans « Visites en cours », les orientations à organiser, et ouvre la visite chez le spécialiste en un clic ; la visite est reliée à l'orientation, qui ne peut être ouverte qu'une fois. Le réglage de l'Axe 1 « orientation payante » agit : s'il est désactivé, la visite chez le spécialiste est couverte par le paiement de la visite d'origine.

- **Ajouté** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0028_orientation_visite_creee.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `core/api.py`, `core/interne/parametres.py`, `medical_workflow/models/consultation.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/tests/test_regles_parcours.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/Pages/Receptionist/` : `VisitesEnCours.jsx`, `CreateVisitModal.jsx`, `Frontend/src/constants/apiRoutes.js`

## 26. Lancement en une commande, sous Windows et sous Ubuntu

J'ai ajouté le lancement en une commande : `demarrer.sh` sous Ubuntu, `demarrer.bat` sous Windows. Le script vérifie Docker et la mémoire, crée la configuration manquante, construit et lance les conteneurs, charge les données de démonstration au premier lancement, les rattache à l'hôpital principal, puis teste l'interface, la passerelle et six comptes. La notice est dans `DEMARRAGE.md`.

J'ai corrigé les réglages de l'hôpital principal sur une machine neuve : l'hôpital n'existait pas encore quand les migrations posaient son fonctionnement en place, et il prenait donc les valeurs par défaut du catalogue (paiement avant les soins aux urgences, actes infirmiers facturés…). La commande de rattachement pose maintenant ces réglages en créant l'hôpital.

J'ai repris les corrections de lancement qui manquaient sur cette branche : fins de ligne Linux imposées aux scripts (sans elles, un clone Windows ne démarre pas), attente d'une vraie connexion à la base par le personnel, une minute de démarrage accordée aux bases, contrôle de santé du personnel sur son port, et modèle `.env.email.example` pour le service des établissements.

- **Ajoutés** : `demarrer.sh`, `demarrer.bat`, `DEMARRAGE.md`, `.gitattributes`, `backend/tenant-service/.env.email.example`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `hopital_principal.py`, `management/commands/rattacher_hopital_principal.py`, `tests_parametres.py`
  - `backend/service-personnel/entrypoint.sh`
  - `backend/docker-compose.yml` et les `docker-compose.yml` de `Medical-Monitoring`, `Gestion-Infrastructures`, `fultang-compta-financiere`, `ComptaMatiere`, `tenant-service`

## 27. Écran du médecin : allergie, hospitalisation

J'ai corrigé l'alerte allergie à la prescription : c'était une fenêtre du navigateur, que l'on valide d'un geste sans la lire ; c'est maintenant une fenêtre de l'application qui nomme l'allergie et sa manifestation, avec « Ne pas prescrire » et un bouton rouge « Prescrire quand même ».

J'ai corrigé l'affichage du statut de l'hospitalisation : le médecin voyait le code brut « EN_ATTENTE_LIT » ; il voit maintenant « En attente du lit », « Hospitalisé », « En cours de sortie »…

J'ai corrigé la liste des services proposés pour une hospitalisation : elle contenait des services sans aucun lit (caisse, laboratoire…), où le patient restait bloqué faute de salle ; seuls les services qui ont des lits sont maintenant proposés.

- **Modifiés** :
  - `Frontend/src/Utils/allergies.js`
  - `Frontend/src/Pages/Doctor/ConsultationPage.jsx`, `Frontend/src/Pages/Specialist/SpecialistConsultationPage.jsx`

## 28. Parcours patient rejoué à l'écran : laboratoire, hospitalisation, sortie

J'ai corrigé le séjour facturé à 0 FCFA : dans les tarifs, « Hospitalisation (6+ jours) » à 0 FCFA écrasait le prix du type ; le séjour passait « sans frais » et le patient sortait sans le payer. Un tarif à 0 n'écrase plus le prix d'un type.

J'ai corrigé la fin du séjour : aucun écran n'appelait la sortie financière, l'hospitalisation restait « en cours de sortie » et le lit occupé. Le séjour se termine maintenant de lui-même quand la caisse l'encaisse après la sortie médicale ; l'infirmière peut aussi « Clore le séjour » (refusé par le serveur si l'établissement exige le solde et qu'il n'est pas payé).

J'ai corrigé les soins dans le dossier (HOS-A2) : le serveur ne savait pas relire les soins d'un patient, et l'écran n'affichait que ceux « sans visite », alors que chaque soin est rattaché à la visite. Les soins du séjour s'affichent, datés (médical 0029).

J'ai corrigé le dossier vu par l'infirmière : nom du médecin au lieu de son identifiant, statut réel de l'examen et résultat validé lisible.

J'ai corrigé les écrans du laboratoire et du médecin : statuts d'examen en clair (« Prélevé », « Résultat saisi », « Validé ») au lieu des codes bruts, la liste et la fiche disent la même chose.

J'ai corrigé les refus des règles de l'établissement : l'écran montrait « Vous n'avez pas les droits » ; il montre maintenant la raison donnée par le serveur (par exemple « Patient hospitalisé : les résultats sont remis au médecin seulement »).

J'ai corrigé la sortie médicale : le type de sortie se tapait en code dans une fenêtre du navigateur (« AUTORISEE, CONTRE_AVIS ou EVASION ») ; c'est maintenant un choix dans une fenêtre de l'application.

J'ai corrigé l'hospitalisation : seuls les services qui ont des lits sont proposés (le nombre de places était lu dans le mauvais champ) ; les salles portent le nom du service au lieu de « Service #6 » ; « Administrer un soin » n'est plus proposé avant l'affectation d'un lit (HOS-A1).

J'ai retiré les références internes affichées à l'utilisateur (« CORR-A4-002 », « RG-WP-013 »…), et le médecin est prévenu s'il termine une consultation sans diagnostic.

- **Ajoutés** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0029_soin_date_heure.py`, `Frontend/src/Utils/statutExamen.js`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `patient/views.py`, `medical_workflow/models/hospitalization.py`, `medical_workflow/serializers.py`, `medical_workflow/views_interne.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`
  - `Frontend/src/` : `Utils/formatApiError.js`, `constants/apiRoutes.js`, `Pages/Laboratory/` (`LaboratoryReception.jsx`, `LaboratoryAnalyse.jsx`, `LaboratoryResults.jsx`, `LaboratoryHistory.jsx`), `Pages/Nurse/` (`NurseHospitalizations.jsx`, `NurseAssignRoomModal.jsx`, `ConsultationHistory.jsx`, `PatientParameters.jsx`), `Pages/Doctor/` (`ConsultationPage.jsx`, `DoctorExamsList.jsx`), `Pages/Receptionist/ScheduleAppointmentModal.jsx`, `Pages/ComptaMatiere/EmitNeed.jsx`

## 29. Accueil, rendez-vous et caisse : cas particuliers rejoués à l'écran

J'ai corrigé les doublons de patients (ACC-3) : sans date de naissance, rien n'était vérifié ; l'accueil est maintenant prévenu quand un patient de même nom et de même téléphone existe déjà, et peut renoncer.

J'ai corrigé le nom du médecin des rendez-vous : l'accueil affichait « Dr. #A6272138 » ; le serveur renvoie maintenant le nom avec chaque rendez-vous.

J'ai corrigé le solde théorique de la caisse (CAI-6) : une quittance encaissée avant le début nominal de la période (caisse « 07h–19h » ouverte à 5 h) n'était pas comptée. La caisse compte depuis son ouverture réelle, et le solde d'une caisse ouverte est calculé à chaque lecture.

J'ai corrigé deux libellés : « Date et heure » au lieu de « date heure » dans les messages d'erreur, et le statut de la visite en clair dans le dossier du médecin.

- **Modifiés** :
  - `Frontend/src/` : `Pages/Receptionist/addNewPatientModal.jsx`, `Pages/Doctor/DoctorPatientMedicalFolder.jsx`, `Utils/formatApiError.js`
  - `backend/Medical-Monitoring/backend/patient_informations/serializers.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/caisse_journaliere.py`, `serializers/__init__.py` ; `apps/integration/tests_reglages_caisse.py`

## 30. Comptabilité matière, Sprint 1 : sorties, rapports, livraison, inventaire, PDF

J'ai corrigé l'enregistrement d'une sortie de plusieurs articles : l'en-tête, les lignes et la baisse du stock passent maintenant par une seule route, dans une seule transaction ouverte sur la base de l'établissement. Si un article manque en stock, rien n'est enregistré et le message dit lequel. Les articles sont verrouillés pendant l'opération, deux lignes du même article comptent ensemble, et le code, le nom, le type et le prix sont lus dans le catalogue. Le stock ne baisse qu'à un seul endroit (`LigneSortie.save`). L'ancienne route (`POST /sorties/` puis `POST /lignes-sortie/`) est conservée pour les autres appels ; l'écran « Enregistrer une sortie » utilise la nouvelle.

J'ai ajouté les tests des rapports (CM-S1-03) : rapport relu après coup, objet de 100 caractères accepté en entier, envoyés et reçus distincts, rapport reçu et marqué lu par le destinataire.

J'ai corrigé l'objet des rapports : l'écran le coupait à 10 caractères, il en accepte 100 (RAP-1). Les rapports reçus et envoyés sont dans deux onglets distincts.

J'ai ajouté la page « Rapports reçus » du responsable RH : un rapport qui lui était adressé partait sans erreur mais il n'avait aucun écran pour le lire (CM-R9). Il lit le rapport, qui passe à « lu ».

J'ai corrigé le choix « Matériel existant » / « Nouveau matériel » du formulaire de livraison : la case affichait « Matériel existant » décochée et passait en création une fois cochée. Ce sont maintenant deux boutons de choix, « Matériel existant » par défaut (CM-R3).

J'ai retiré les boutons en double de la fenêtre d'un inventaire : il reste « Télécharger PDF » et « Fermer » en bas (CM-R8).

J'ai corrigé les prix du PDF « Liste du matériel » : « 1 500 » s'imprimait « 1 / 5 0 0 », car la police du PDF ne dessine pas l'espace fine du format français (CM-R7).

- **Ajoutés** :
  - `backend/ComptaMatiere/core/tenant_routing/transactions.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/serializers/sortie_complete.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/tests/` : `test_sortie_complete.py`, `test_rapports_sprint1.py`
  - `Frontend/src/Pages/Infrastructure/RhRapportsPage.jsx`, `Frontend/src/Utils/formatMontantPdf.js`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/views/livraison_sortie.py` (route `POST /sorties/enregistrer/`)
  - `Frontend/src/Pages/ComptaMatiere/` : `RegisterOutput.jsx`, `AccountantReports.jsx`, `RegisterDelivery.jsx`, `AccountantInventoryArchives.jsx`, `MaterialList.jsx`
  - `Frontend/src/Pages/Infrastructure/infrastructureNavLink.js`, `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/comptabiliteMatiereApi.js`

## 31. Comptabilité matière, Sprint 2 : circuit des besoins, catalogue, évaluation

J'ai corrigé le changement d'état des besoins : un seul module (`workflow_besoin.py`) décide des passages autorisés (non traité → en cours → approuvé → traité ; rejet possible avant traitement ; traité et rejeté sont définitifs). Avant, chaque écran écrivait librement le statut, et un besoin déjà traité pouvait être rejeté : c'est la cause probable des rejets « aléatoires » vus chez le Directeur. Toutes les routes existantes (PATCH, PUT, `modifier_statut`) passent par ce module ; redemander l'état actuel ne change rien. La ligne du besoin est verrouillée pendant le changement.

J'ai ajouté l'historique des changements d'état (qui, quand, d'où vers où, motif) et la route `POST /besoins/{id}/changer-statut/`, qui exige le motif d'un rejet (BES-3).

J'ai ajouté un code unique à chaque besoin (`BES-<numéro>-<suffixe>`). Avant, l'écran fabriquait « BES-<numéro> » pour relier le besoin à sa demande d'achat : après un nouveau peuplement de la base, le même numéro pouvait désigner un autre besoin. Les besoins existants gardent « BES-<numéro> » pour ne pas casser les demandes d'achat déjà transmises.

J'ai relié les lignes de besoin au catalogue (BES-4, DA-1) : quand une ligne désigne un article, son nom et son prix d'achat viennent du catalogue, et le besoin expose un montant estimé (les lignes hors catalogue ne comptent pas, aucun prix n'est inventé). Les articles d'un besoin ne se modifient plus une fois le besoin examiné.

J'ai ajouté l'évaluation d'un besoin sur le stock réel (EVA-2), `GET /besoins/{id}/evaluation/` : stock, consommation des 90 derniers jours, jours avant rupture, quantité servie depuis le stock, quantité et montant à commander. Un article hors catalogue est signalé « à préciser » au lieu d'être rapproché d'un nom voisin.

J'ai relié le formulaire « Émettre un besoin » au catalogue : choisir un article dans la liste proposée envoie son identifiant ; le formulaire affiche le prix de chaque article et le montant estimé du besoin. Un nom tapé sans choisir dans la liste reste accepté et est signalé « hors catalogue ».

J'ai corrigé l'écran du Directeur : il affiche le nom du demandeur au lieu de « Personnel #<identifiant> » (DIR-1, CM-R2) et le montant estimé du besoin. La demande d'achat transmise à la comptabilité financière porte ce montant au lieu de « quantité × 5 000 FCFA » ou de 50 000 FCFA par défaut, valeurs inventées (DA-1) ; un montant partiel est signalé.

J'ai ajouté la page « Suivi des besoins » du comptable matière : chaque besoin avec son état, ses articles, son historique et le motif d'un rejet (BES-3), et une fenêtre « Évaluer » qui affiche l'évaluation calculée par le serveur (EVA-2).

Deux contrôles arrivent derrière un drapeau, éteints par défaut : `BESOIN_CATALOGUE_OBLIGATOIRE` (une ligne doit désigner un article du catalogue) et `BESOIN_CONTROLE_ROLES` (seul le directeur approuve ou rejette, seul le comptable matière clôture).

- **Ajoutés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/` : `workflow_besoin.py`, `evaluation_besoin.py`, `models/historique_besoin.py`, `migrations/0016_besoin_workflow_catalogue.py`, `tests/test_besoins_sprint2.py`
  - `backend/ComptaMatiere/core/tenant_routing/transactions.py`
  - `Frontend/src/Pages/ComptaMatiere/SuiviBesoins.jsx`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/` : `models/__init__.py`, `models/besoin.py`, `models/ligne_besoin.py`, `serializers/besoin.py`, `serializers/ligne_besoin.py`, `views/besoin.py`
  - `backend/ComptaMatiere/core/settings.py`
  - `Frontend/src/Pages/ComptaMatiere/` : `EmitNeed.jsx`, `AccountantNavLink.js`, `Frontend/src/Pages/Director/DirectorApprovals.jsx`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`, `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/comptabiliteMatiereApi.js`

## 32. Socle comptable de la compta financière : moteur d'écritures, numérotation continue, contre-passation

Feuille de route de la comptabilité financière, package 1 (points 1.1 à 1.5) ; écarts API-1 et ECR-1 ; tâche 3 de la feuille de route du sous-groupe.

J'ai corrigé l'intangibilité des écritures (API-1) : une écriture validée et ses lignes ne peuvent plus être modifiées ni supprimées, ni par l'API (réponse 409 avec un message qui renvoie à la contre-passation) ni par le code (garde dans les modèles). Une écriture en brouillon reste modifiable.

J'ai ajouté un moteur d'écritures unique, par lequel passent désormais les sept endroits qui fabriquaient des écritures (quittance, dépense menue, facture fournisseur, ordre de paiement, report à nouveau, saisie manuelle, données de démonstration). Il refuse une écriture déséquilibrée (ECR-1), une ligne sans compte ou à la fois au débit et au crédit, un montant négatif, un exercice clôturé et une date hors de l'exercice ; si une règle refuse, rien n'est enregistré.

J'ai ajouté le paramétrage des comptes par établissement : le code demande un rôle (« caisse », « produits_prestations »…), jamais un numéro ; le compte retenu doit exister, être actif et appartenir à la classe attendue. Un état de conformité est lisible par l'API. Écart relevé et laissé pour décision : le plan de démonstration nomme 641 « Salaires », alors qu'en SYSCOHADA les salaires relèvent de la classe 66.

J'ai ajouté la numérotation continue des pièces : à la validation, chaque écriture reçoit un numéro par journal et par exercice (`JC-2026-000001`), attribué sous verrou de ligne, sans trou ni doublon même en cas de validations simultanées ; la série repart à 1 à chaque exercice. Les écritures déjà validées sont numérotées par une migration, dans l'ordre chronologique. Un contrôle de continuité liste les numéros manquants (API et onglet de l'écran « Journaux & Écritures »).

J'ai ajouté la contre-passation : depuis une écriture validée, l'écriture inverse est enregistrée au journal des opérations diverses, datée du même jour, liée à l'origine et validée ; le motif est obligatoire, une écriture ne se contre-passe qu'une fois, et une contre-passation ne se contre-passe pas. Une quittance dont l'écriture est annulée redevient « à comptabiliser ». L'action est tracée dans la piste d'audit.

J'ai corrigé le filtre par journal de l'écran « Journaux & Écritures », qui vidait la liste.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/comptabilite/` : `moteur.py`, `parametrage.py`, `tests_socle_ecritures.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/models/` : `sequence_piece.py`, `parametre_compte.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/migrations/` : `0008_socle_ecritures_numerotation_contre_passation.py`, `0009_numeroter_ecritures_validees_existantes.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/comptabilite/models/` : `__init__.py`, `ecriture_comptable.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/` : `serializers/__init__.py`, `views/__init__.py`, `tresorerie_helper.py`, `management/commands/seed_demo.py`
  - `backend/fultang-compta-financiere/apps/caisse/views/__init__.py`
  - `backend/fultang-compta-financiere/apps/sorties/views/__init__.py`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/accountantApi.js`
  - `Frontend/src/Pages/Accountant/Ecritures/EcrituresComptables.jsx`

Tests : 39 nouveaux tests, dans un établissement de test (dont un test de charge de validations simultanées, sur PostgreSQL). Aucun nouvel échec : les 47 échecs restants de la compta financière existaient déjà dans la version des aînés.

Après le premier passage des testeurs :

J'ai corrigé la présentation de l'écran « Journaux & Écritures », qui ne ressemblait pas aux autres pages du comptable et dont le tableau débordait : cartes, boutons et format des montants du thème du comptable, largeurs de colonnes fixées pour tenir sur un écran de portable (la colonne « Équilibre » ne figure plus que dans le détail : une écriture validée est toujours équilibrée), libellé tronqué avec infobulle, icônes à la place des émojis.

J'ai corrigé la confusion entre deux numéros affichés côte à côte : la colonne « N° de pièce » porte le numéro de l'écriture dans son journal (`JB-2026-000002`), la colonne « Pièce » devient « Justificatif » (la quittance d'origine, `QT-…`) ; le numéro interne `EC-…` ne figure plus que dans le détail. La page « Comptabilisation » annonce le numéro de pièce de l'écriture générée.

J'ai corrigé l'ordre du journal : à date égale, la dernière écriture validée passe en premier (serveur et écran).

J'ai corrigé le filtre par journal, d'où l'on ne pouvait plus revenir à « Tous les journaux » (de même pour le filtre des comptes du grand livre).

- **Modifiés** :
  - `Frontend/src/Pages/Accountant/Ecritures/EcrituresComptables.jsx`
  - `Frontend/src/Pages/Accountant/Quittances/Comptabilisation.jsx`
  - `backend/fultang-compta-financiere/apps/comptabilite/views/__init__.py`

## 33. Personnel et infrastructures : base de non-régression (Sprint 2, ticket IP-S1-01)

J'ai corrigé les 7 tests des infrastructures qui échouaient en 401 (AH-15) : ils appelaient l'API sans l'identité ajoutée par la passerelle. Ils tournent maintenant dans un établissement de test (`DansUnEtablissementMixin` : en-têtes `X-User-ID`, `X-User-Roles`, `X-Tenant-ID`, seule la base est simulée, service « Gestion des infrastructures » déclaré activé). Le test de création d'une salle envoie la capacité sous le nom de l'API, `nb_places_total`, comme l'écran.

J'ai corrigé les 5 tests du personnel en échec : ils créaient un agent sans date d'embauche, devenue obligatoire (`views.py`, CORR-A4-006). Deux d'entre eux dépendaient aussi de l'ordre des tests (404 seuls, 400 dans la suite) : leur établissement de test déclare maintenant ses services fonctionnels activés.

J'ai ajouté une vérification par la passerelle : chaque profil de démonstration se connecte puis fait un appel métier, et les points encore ouverts sont signalés sans compter comme un échec (droits par rôle AH-29, nom du service des salles).

Aucun code de l'application n'est modifié. Résultat : personnel 85 tests OK (avant : 5 en échec), infrastructures 52 tests OK (avant : 7 en échec).

Constaté, à corriger avec IP-S1-06 : une salle créée sans capacité arrive vide en base et le serveur répond 500 au lieu de 400.

- **Ajoutés** :
  - `backend/tests/passerelle/verif_personnel_infrastructures.py`
- **Modifiés** :
  - `backend/Gestion-Infrastructures/infrastructures/tests.py`
  - `backend/service-personnel/service_personnel/api/tests.py`

## 34. Personnel et infrastructures : droits par rôle sur les écritures (Sprint 2, ticket IP-S1-04)

J'ai corrigé l'absence de contrôle de rôle sur les écritures du personnel et des infrastructures (AH-29) : tout compte connecté pouvait modifier ou supprimer un agent, réinitialiser le mot de passe d'un autre (le nouveau mot de passe lui était renvoyé), modifier un service, créer une prime, supprimer un bâtiment ou une salle. Les nouveaux droits sont derrière deux drapeaux, éteints par défaut : `RH_PERMISSIONS_ENFORCED` (personnel) et `INFRA_PERMISSIONS_ENFORCED` (infrastructures). Drapeau éteint, rien ne change.

Drapeaux allumés :
- la lecture reste ouverte à tout compte connecté (l'accueil lit les médecins, les soins lisent les salles) ;
- un agent ordinaire est créé, modifié et supprimé par le responsable RH seulement ; un compte administrateur, directeur ou RH par la direction seulement (position B du sous-groupe, à confirmer avec l'Axe 1) ; la même règle s'applique aux routes par poste (`/medecins/`, `/admins/`…) ;
- seule la direction définit le mot de passe d'un autre agent et réinitialise un mot de passe ;
- « changer son mot de passe » vise toujours le compte connecté (`X-User-ID`) : l'e-mail envoyé est ignoré ;
- personne ne supprime son propre compte ;
- modifier un service : direction ; primes : RH et direction ;
- bâtiments, étages, salles et leurs types : direction (un circuit de validation des bâtiments, comme pour les services, reste à concevoir).

Un rôle sans droit est refusé avant toute recherche : il n'apprend pas si l'agent existe.

Vérifié : personnel 97 tests OK (85 avant, 12 nouveaux), infrastructures 56 tests OK (52 avant, 4 nouveaux) ; à travers la passerelle, drapeaux allumés, la vérification de la section 33 garde toute sa partie A et passe à « FERMÉ » les trois sondes de droits.

- **Modifiés** :
  - `backend/service-personnel/service_personnel/api/permissions.py`, `api/views.py`, `api/tests.py`, `service_personnel/settings.py`
  - `backend/Gestion-Infrastructures/config/permissions.py`, `config/settings.py`, `infrastructures/views.py`, `infrastructures/tests.py`, `docker-compose.yml`
  - `backend/docker-compose.yml`

## 35. Personnel et infrastructures : page « Chambres » blanche pour l'administrateur et le directeur (Sprint 2, recette d'IP-S1-04)

J'ai corrigé la page `/admin/chambres`, toute blanche pour l'administrateur comme pour le directeur (scénarios D9 et D10 du guide de test). La page utilisait `CustomDashboard` sans l'importer : une fusion avait ajouté l'import de `EtablissementLayout` sans changer le rendu. Le navigateur levait `ReferenceError: CustomDashboard is not defined`. La page passe maintenant par `EtablissementLayout`, qui montre le menu de l'administrateur ou celui du directeur selon le compte, et qui transmet le contrôle du service fonctionnel `GESTION_INFRASTRUCTURES`.

Vérifié dans Chrome, front reconstruit : la page affiche les 5 salles avec le menu de l'administrateur, puis avec celui du directeur ; plus aucune erreur dans la console.

Reste à faire, noté pour IP-S1-06 : la suppression d'une salle n'a pas de bouton (`handleDelete` n'a jamais été branché), à décider avec la règle des ressources critiques ; la colonne « Service » montre encore « Service #6 ».

- **Modifiés** :
  - `Fultang-Core/Frontend/src/Pages/AdminViews/AdminChambresPage.jsx`
  - `Fultang-Core/Frontend/src/Pages/AdminViews/EtablissementLayout.jsx`

## 36. Personnel : données de démonstration non destructives (Sprint 2, ticket IP-S1-05)

J'ai corrigé le chargement des données de démonstration du personnel (`seed_data.py`), lancé à chaque démarrage du conteneur. Il réécrivait chaque compte de démonstration : mot de passe, nom, statut, service. Il renommait aussi les services modifiés à l'écran. Un redémarrage défaisait donc le travail du RH et les mots de passe changés, et chaque bascule de drapeau d'IP-S1-04 remettait les mots de passe.

Désormais :
- au démarrage, le chargement n'a lieu que si `SEED_DEMO=1` (`entrypoint.sh`). La pile locale (`backend/docker-compose.yml`) le met à 1 par défaut, pour garder les comptes de `credentials.md` ; `SEED_DEMO=0` ne charge rien ;
- un compte ou un service qui existe déjà n'est pas modifié ; seul un service manquant est complété ;
- un compte rangé dans la table d'un autre poste (ancien chargement) change de table en gardant son identifiant, son mot de passe et son statut ;
- les papiers de démonstration (CNI, contrat, CV) ne sont attachés qu'aux comptes de démonstration, jamais à un agent créé à l'écran ;
- pour remettre volontairement les comptes de démonstration à neuf, mots de passe compris : `python seed_data.py --reinitialiser` (utilisé par `reset_and_seed.sh`).

J'ai aussi rendu les tests indépendants de l'environnement du conteneur : avec `RH_PERMISSIONS_ENFORCED=1` dans le conteneur, 5 tests échouaient et 2 tombaient en erreur, parce qu'ils supposaient le drapeau éteint. Pendant `manage.py test`, les deux drapeaux d'IP-S1-04 sont maintenant éteints, et les tests des droits les allument eux-mêmes.

Vérifié : personnel 104 tests OK (97 avant, 7 nouveaux), drapeau allumé dans le conteneur ; infrastructures 56 OK. En vrai : un champ d'un compte de démonstration modifié en base est resté tel quel après un redémarrage du personnel ; les empreintes des mots de passe, noms et statuts sont identiques avant et après.

- **Modifiés** :
  - `backend/service-personnel/service_personnel/seed_data.py`, `api/tests.py`, `service_personnel/settings.py`
  - `backend/service-personnel/entrypoint.sh`, `backend/docker-compose.yml`, `backend/reset_and_seed.sh`
  - `backend/Gestion-Infrastructures/config/settings.py`

## 37. Personnel : corrections d'écran issues de la recette (Sprint 2, ticket IP-S2-R1)

J'ai corrigé les écarts d'écran relevés à la recette du 26/12 dans l'espace RH et sur l'accueil de l'administrateur :
- l'espace RH (accueil, personnel, services, rapports) n'avait pas de barre d'en-tête : il a maintenant celle des autres rôles (nom de l'agent connecté, changement de mot de passe, déconnexion) ;
- l'accueil RH comptait tout le personnel sous « Personnel actif » : il ne compte plus que les agents au statut « Actif » ;
- l'accueil de l'administrateur disait que le personnel était géré « par le module RH (Infrastructures) » : il dit maintenant que c'est le responsable RH, depuis son espace. La carte « Compte responsable RH » et son bouton réagissent au survol, comme les autres cartes ;
- la fenêtre d'ajout d'un agent :
  - a un bouton « Copier les identifiants » après la création, qui marche aussi quand on ouvre l'application par l'adresse IP du poste ;
  - ne propose plus de service pour un compte RH, administrateur ou directeur, et n'envoie plus de service pour ces postes ;
  - choisit le poste d'office quand un seul est possible (« Créer un compte RH »), sans le sélecteur de catégorie ;
- la page « Rapports reçus » du RH dit d'où viennent les rapports (le comptable matière) et qu'ouvrir un rapport le marque comme lu.

Vérifié dans Chrome, front reconstruit : en-tête présent sur la page « Rapports reçus » du RH ; fenêtre « Créer un compte RH » de l'administrateur avec le poste choisi, sans service ni catégorie ; nouveau texte de l'accueil de l'administrateur.

- **Ajouté** : `Fultang-Core/Frontend/src/Pages/Infrastructure/RhNavBar.jsx`
- **Modifiés** :
  - `Fultang-Core/Frontend/src/Pages/Infrastructure/RhHomePage.jsx`, `RhPersonnelPage.jsx`, `RhServicesPage.jsx`, `RhRapportsPage.jsx`
  - `Fultang-Core/Frontend/src/Pages/AdminViews/AdminHomePage.jsx`, `Personnel/AddPersonnelModal.jsx`

## 38. Personnel : statuts fiables, compte non actif refusé, mot de passe à changer (Sprint 2, ticket IP-S1-03)

J'ai corrigé trois défauts liés à la connexion des agents.

**Statuts.** La fenêtre de modification du RH envoyait `actif`, `licencie`, `retraite`, et la modification générique (`PUT/PATCH /api/personnel/<id>/`) les enregistrait tels quels. Ce ne sont pas des valeurs du modèle (`Actif`, `Congé`, `Suspendu`, `Autre`) : la liste affichait un statut gris, et la passerelle, qui refuse au renouvellement du jeton tout statut différent de `Actif`, aurait déconnecté l'agent. Désormais :
- deux statuts rejoignent le modèle, `Licencié` et `Retraité` ;
- toute écriture (route générique et routes par poste) remet en forme un statut écrit en minuscules ou sans accent, et refuse un statut inconnu (400) ;
- la migration 0013 a corrigé les statuts mal écrits déjà en base (un médecin était en `actif`) ; une valeur qui ne désigne aucun statut devient `Autre` ;
- la fenêtre de modification propose les six statuts du modèle, chacun avec sa couleur dans la liste du RH.

**Compte non actif.** Drapeau `RH_PERMISSIONS_ENFORCED` allumé, un agent dont le statut n'est pas `Actif` est refusé à la connexion (403, `code: compte_non_actif`), avec le message « Ce compte n'est pas actif (statut : …). Adressez-vous au responsable RH. » Le contrôle a lieu après celui du mot de passe : avec un mauvais mot de passe, la réponse reste « Identifiants invalides » et ne dit rien du statut. La passerelle transformait toute réponse autre que 200 en « Identifiants invalides » (401) : elle transmet maintenant un 403 du personnel avec son message, ce qui sert aussi au compte administrateur en attente d'activation.

**Mot de passe à changer.** Nouveau champ `doit_changer_mot_de_passe`, en lecture seule pour les clients. Il est posé quand quelqu'un d'autre fixe le mot de passe (création par le RH ou par une route par poste, réinitialisation, mot de passe défini par la direction), et levé quand l'agent change le sien. La réponse de connexion garde ses champs (`id`, `email`, `roles`, `nom`, `prenom`, `service_id`, `service_nom`) et ajoute `doit_changer_mot_de_passe`. L'en-tête commun ouvre alors la fenêtre « Première connexion », qu'on ne peut pas fermer avant le changement.

Vérifié :
- personnel 115 tests OK (104 avant, 11 nouveaux), infrastructures 56 OK, passerelle 60 OK (3 nouveaux) ;
- en vrai, par la passerelle, avec un agent d'essai supprimé ensuite : création par le RH, première connexion avec `doit_changer_mot_de_passe` vrai, changement, reconnexion à faux ; « suspendu » écrit en minuscules enregistré `Suspendu` ; connexion refusée avec le message ;
- à l'écran, dans Chrome : message du compte suspendu sur la page de connexion ; fenêtre « Première connexion » après une réinitialisation par l'administrateur.

- **Ajouté** :
  - `backend/service-personnel/service_personnel/api/migrations/0013_statuts_et_mot_de_passe_a_changer.py`
  - `backend/api-gateway/tests/test_login_compte_non_actif.py`
- **Modifiés** :
  - `backend/service-personnel/service_personnel/api/models.py`, `api/serializers.py`, `api/views.py`, `api/tests.py`
  - `backend/api-gateway/app/main.py`
  - `Fultang-Core/Frontend/src/Utils/Provider.jsx`, `GlobalComponents/AppHeader.jsx`, `Pages/AdminViews/Personnel/EditPersonnelModal.jsx`, `Pages/Infrastructure/RhPersonnelPage.jsx`, `i18n/locales/fr.json`, `i18n/locales/en.json`

Complément (relecture du 26/12) : la liste des statuts de l'interface (`constants/personnelPostes.js`, `BACKEND_STATUTS`) est la seule source des statuts, avec leur couleur. Elle sert au filtre et aux étiquettes de la vue « Personnel » de la direction, et à la fenêtre de modification. Le filtre ne proposait ni « Licencié » ni « Retraité ».
- **Modifiés (complément)** : `Fultang-Core/Frontend/src/constants/personnelPostes.js`, `Pages/AdminViews/AdminPersonnelPage.jsx`, `Pages/AdminViews/Personnel/EditPersonnelModal.jsx`

## 39. Personnel : compte RH d'un établissement créé une seule fois, mots de passe temporaires robustes (Sprint 2, ticket IP-S1-02)

J'ai ajouté la commande `ensure_rh_account` (position E du sous-groupe), qui crée le compte du responsable RH d'un établissement pour l'outil de provisionnement de l'Axe 1 :

`python manage.py ensure_rh_account <tenant_id> --email … --nom … --prenom … --date-naissance AAAA-MM-JJ [--date-embauche …] [--contact …] [--adresse …] [--autre-rh]`

Elle écrit une seule ligne JSON. Relancée, elle ne change rien :
- `cree` : compte créé dans la base de l'établissement, avec un mot de passe temporaire renvoyé une seule fois ; le RH devra le changer à sa première connexion ;
- `existant` : un compte RH avec cet e-mail existe déjà, il est laissé tel quel (mot de passe compris) ;
- `deja_un_rh` : l'établissement a déjà un autre responsable RH ; rien n'est créé, sauf avec `--autre-rh` ;
- `conflit` (code de sortie 1) : l'e-mail appartient à un agent d'un autre poste ;
- `erreur` (code de sortie 1) : identifiant d'établissement ou date invalide.

J'ai aussi corrigé la faiblesse des mots de passe temporaires (création d'un agent, réinitialisation) : ils valaient « Fultang@ » suivi de 3 chiffres, soit 900 valeurs, devinables malgré la limite de 5 connexions par minute. Ils gardent le préfixe « Fultang@ », suivi de 6 caractères alphanumériques et d'un chiffre tirés par le module `secrets` (plus de 10^11 valeurs). Ils respectent les règles de la fenêtre de changement de mot de passe.

Vérifié :
- personnel 121 tests OK (115 avant, 6 nouveaux) ;
- en vrai, sur l'hôpital principal : `existant` pour `rh@fultang.local`, `deja_un_rh` pour un autre e-mail, `cree` puis `existant` avec `--autre-rh`, `conflit` pour l'e-mail d'une infirmière. Le RH d'essai s'est connecté par la passerelle avec le rôle `ResponsableRH`, avec le mot de passe à changer, puis il a été supprimé.

- **Ajouté** : `backend/service-personnel/service_personnel/api/management/commands/ensure_rh_account.py`
- **Modifiés** : `backend/service-personnel/service_personnel/api/utils.py`, `api/tests.py`

## 40. Infrastructures : arborescence, vrai nom du service des salles, contrôle du service, capacité obligatoire, responsable en UUID, langue (Sprint 2, ticket IP-S1-06)

J'ai corrigé et complété le service des infrastructures :
- **nom du service** : les salles affichaient « Service #6 », parce que l'API n'avait que l'identifiant. Elle lit maintenant le nom au personnel (`config/personnel_client.py`), en transmettant l'identité reçue de la passerelle (`X-User-ID`, `X-User-Roles`, `X-Tenant-ID`), avec 3 s de délai et 60 s de cache par établissement. Une liste de salles ne lit le personnel qu'une fois. Si le personnel ne répond pas, la liste s'affiche quand même, avec « Service #n » ;
- **contrôle du service** (drapeau `VALIDATE_SERVICE_ID`, éteint par défaut) : une salle liée à un service qui n'existe pas dans l'établissement est refusée (400, « Le service n° … n'existe pas dans cet établissement »). Un service créé entre-temps est relu avant de refuser ; si le personnel ne répond pas, 503 et rien n'est enregistré ;
- **capacité** : créer une salle sans `nb_places_total` donnait une erreur serveur (500) ; c'est maintenant un 400 avec un message ;
- **arborescence** : `GET /api/arborescence/` (passerelle : `/infrastructure/arborescence/`) renvoie bâtiments → étages → salles, avec le nom réel des services, les totaux (bâtiments, étages, salles, places, places disponibles) et `noms_des_services_lus`. Sans bâtiment, la réponse est `{"batiments": []}`, jamais une erreur ;
- **responsable d'un bâtiment** : `Batiment.responsable_id` était un entier, qui ne pouvait désigner aucun agent (les agents ont des UUID) ; c'est maintenant un UUID (migration 0006). La seule valeur en base (`1`) ne désignait personne : elle est vidée ;
- **page « Chambres »** : un refus de l'API s'affiche avec son motif au lieu de « Erreur lors de la sauvegarde ».

**Langue de l'interface** (fichier commun `i18n/i18n.js`) : la langue suivait celle du navigateur, avec l'anglais par défaut. Un navigateur réglé en `en-US` affichait donc les écrans traduits en anglais au milieu de textes écrits en français, et l'en-tête affichait « FR » parce qu'il ne reconnaissait pas `en-US`. Le français est maintenant la langue par défaut, l'anglais reste au choix de l'agent dans le sélecteur de l'en-tête, et une ancienne langue détectée (`en-US`) est oubliée.

Vérifié :
- infrastructures 69 tests OK (56 avant, 13 nouveaux) ;
- en vrai par la passerelle, avec le vrai personnel : les 5 salles portent leur service (Maternité, Radiologie, Chirurgie) ; arborescence de 1 bâtiment, 3 étages, 5 salles ; service 99 refusé (400) ; salle sans capacité refusée (400) ; salle d'essai créée avec « Maternité » puis supprimée ;
- à l'écran, dans Chrome réglé en anglais : page « Chambres » du directeur en français, avec le nom réel des services.

- **Ajoutés** :
  - `backend/Gestion-Infrastructures/config/personnel_client.py`
  - `backend/Gestion-Infrastructures/infrastructures/migrations/0006_batiment_responsable_uuid.py`
- **Modifiés** :
  - `backend/Gestion-Infrastructures/infrastructures/models.py`, `serializers.py`, `views.py`, `urls.py`, `tests.py`
  - `backend/Gestion-Infrastructures/config/settings.py`, `docker-compose.yml`, `seed_infrastructure.py`
  - `Fultang-Core/Frontend/src/i18n/i18n.js`, `Utils/formatApiError.js`, `Pages/AdminViews/AdminChambresPage.jsx`
  - `backend/tests/passerelle/verif_personnel_infrastructures.py` (l'arborescence rejoint la partie A)

## 41. Personnel et infrastructures : vue « Personnel » de la direction et vue d'ensemble des infrastructures (Sprint 2, ticket IP-S1-08, première partie)

J'ai ajouté deux écrans qui manquaient :
- **vue « Personnel » de la direction** (`/admin/personnel`, menu « Personnel » de l'administrateur et du directeur). La route renvoyait vers l'espace RH, interdit à l'administrateur : la direction ne voyait aucun agent, ne pouvait ni réinitialiser un mot de passe ni gérer les comptes de direction que l'API lui réserve (scénarios D4 à D6 de la recette). La page :
  - montre tout le personnel (recherche et filtres) ;
  - explique que les agents ordinaires sont recrutés et modifiés par le responsable RH ;
  - ne propose la modification et la suppression que pour les comptes de direction (responsable RH, administrateur, directeur) ;
  - garde la réinitialisation du mot de passe pour tous, et affiche le nouveau mot de passe une fois, avec un bouton « Copier les identifiants ». Avant, elle annonçait l'envoi d'un e-mail qui n'existe pas ;
  - son bouton « Ajouter un compte de direction » ne propose que ces trois postes ;
- **vue d'ensemble des infrastructures** (SAL-2) : la page `/admin/room-list` n'affichait que « AdminHospitalRooms Page ». Elle montre maintenant, comme le nouvel onglet « Vue d'ensemble » de la page « Infrastructures », l'arbre bâtiments → étages → salles de `GET /infrastructure/arborescence/`. On y voit les totaux, le service, le statut et les places libres de chaque salle. La page n'est jamais blanche : elle montre un chargement, un état vide, ou un message d'erreur avec « Réessayer ». Un bandeau prévient quand le personnel ne répond pas et que les salles n'ont que le numéro de leur service.

La copie des identifiants est mise en commun (`Utils/copierTexte.js`), pour la fenêtre d'ajout d'un agent et pour la réinitialisation.

Vérifié dans Chrome, front reconstruit : vue d'ensemble des infrastructures du directeur (1 bâtiment, 3 étages, 5 salles, avec leur service) ; vue « Personnel » de l'administrateur (20 agents, réinitialisation pour tous, modification seulement pour la direction). La fenêtre du nouveau mot de passe n'a pas été cliquée à l'écran, pour ne pas changer le mot de passe d'un compte de démonstration : l'appel à l'API qu'elle utilise est vérifié (§ 38).

- **Ajoutés** :
  - `Fultang-Core/Frontend/src/Pages/AdminViews/Infrastructures/ArborescenceInfrastructures.jsx`
  - `Fultang-Core/Frontend/src/Utils/copierTexte.js`
- **Modifiés** :
  - `Fultang-Core/Frontend/src/Pages/AdminViews/AdminPersonnelPage.jsx`, `AdminHospitalRooms.jsx`, `AdminChambresPage.jsx`, `newAdminNavLink.js`, `Personnel/AddPersonnelModal.jsx`
  - `Fultang-Core/Frontend/src/Pages/Director/DirectorNavLink.js`
  - `Fultang-Core/Frontend/src/Router/AppRouter.jsx`
  - `Fultang-Core/Frontend/src/services/infrastructureApi.js`, `constants/apiRoutes.js`

## 42. Personnel : page « Services » du responsable RH (Sprint 2, ticket IP-S1-08, deuxième partie)

J'ai refait la page « Services » de l'espace RH, qui n'était qu'une liste (nom, description, effectif, code) sans usage pour le RH. Pour chaque service, elle montre :
- le chef de service, ou « Aucun chef désigné » ;
- l'effectif par poste et le nombre d'agents non actifs ;
- la liste des agents, avec poste, statut et un sélecteur d'affectation (affecter, muter, retirer d'un service).

En tête, trois tuiles (services, agents affectés, agents sans service) et un encadré « À affecter » pour les agents sans service. Une recherche filtre les services. Les comptes de direction (RH, administrateur, directeur) n'apparaissent pas : ils ne dépendent d'aucun service. Un texte rappelle que l'ouverture d'un service passe par le circuit administrateur → directeur → CompuClinic. La page n'est jamais blanche : chargement, erreur avec « Réessayer », ou état vide.

Vérifié dans Chrome, front reconstruit : 10 services, 18 agents affectés ; le panneau « Chirurgie » montre ses 2 agents, leurs postes, leurs statuts et leur affectation. L'affectation utilise la modification d'un agent (`PATCH /personnel/personnel/<id>/`), permise au RH et vérifiée par les tests du § 34.

- **Modifié** : `Fultang-Core/Frontend/src/Pages/Infrastructure/RhServicesPage.jsx`

## 43. Interface commune : bouton « Mon profil » de l'en-tête (Sprint 2, recette du 26/12)

J'ai branché le bouton « Mon profil » de l'en-tête commun (`GlobalComponents/AppHeader.jsx`), qui n'avait aucune action, pour tous les rôles. Il ouvre la fiche de l'agent connecté, en lecture seule : nom, e-mail, poste, service, matricule, date d'embauche, téléphone, statut. Les données sont lues au personnel (`GET /personnel/personnel/<id>/`, lecture ouverte à tout compte connecté) ou, à défaut, prises de la session. Une phrase renvoie au responsable RH pour corriger une information.

Vérifié dans Chrome, front reconstruit : l'infirmière `marie.ateba` voit sa fiche (Maternité, INF001, Actif).

- **Ajouté** : `Fultang-Core/Frontend/src/GlobalComponents/MonProfilModal.jsx`
- **Modifié** : `Fultang-Core/Frontend/src/GlobalComponents/AppHeader.jsx`

## 44. Personnel et infrastructures : drapeaux allumés par défaut (clôture du Sprint 2)

J'ai allumé par défaut les trois drapeaux du sous-groupe, comme décidé à la clôture du Sprint 2 : `RH_PERMISSIONS_ENFORCED`, `INFRA_PERMISSIONS_ENFORCED` et `VALIDATE_SERVICE_ID` valent 1 si la variable n'est pas donnée (réglages et fichiers compose). Les tests restent indépendants de l'environnement : ils éteignent les drapeaux et chaque test de droits les allume lui-même. On éteint un drapeau avec la valeur 0. La position B (« seul le RH gère les agents ordinaires, la direction gère les comptes de direction ») s'applique donc partout.

- **Modifié** : `Fultang-Core/backend/docker-compose.yml`, `Fultang-Core/backend/Gestion-Infrastructures/docker-compose.yml`, `Fultang-Core/backend/Gestion-Infrastructures/config/settings.py`, `config/permissions.py`, `Fultang-Core/backend/service-personnel/service_personnel/service_personnel/settings.py`, `api/permissions.py`

## 45. Personnel : chef de service nommé par le directeur

J'ai réservé la nomination du chef de service au directeur, comme demandé à la recette du 29/12 : le RH affecte les agents, le directeur nomme le chef parmi eux. Avant, le chef se changeait par la modification du service (champ `chef_email`), ouverte à toute la direction, sans contrôle.
- Nouvelle action `POST /personnel/services/<id>/nommer-chef/` (`{"personnel_id": …}`, `null` retire le chef), réservée au directeur quand le drapeau RH est allumé. L'agent doit être actif et déjà affecté au service ; sinon 400 avec la raison.
- Modifier `chef_service_id` ou `chef_email` par `PATCH /services/<id>/` est refusé (403) à qui n'est pas directeur.
- Le service garde qui a nommé et quand (`chef_nomme_par_id`, `date_nomination_chef`, migration 0014).
- La fiche détaillée d'un service (administrateur, directeur) restait à 0 : elle relisait `.data` sur une réponse qui est déjà une liste. Elle montre maintenant l'effectif, l'effectif par poste, les agents et, chez le directeur, le choix du chef.

Le « décret » d'un service reste à préciser avec l'équipe.

- **Modifié** : `api/views.py`, `api/models.py`, `api/serializers.py`, `Frontend/src/Pages/AdminViews/Services/ServiceStatsModal.jsx`, `AdminServicesPage.jsx`, `Pages/Infrastructure/RhServicesPage.jsx`
- **Ajouté** : `api/migrations/0014_rh_contrats_conges_planning_paie.py` (partie service), `api/tests_rh.py` (`NominationChefTests`)

## 46. Personnel : contrats, congés, planning et paie (RG-PI-02, BF-32, RH-3)

J'ai construit la gestion RH qui manquait (la feuille de route la classait en priorité 2) :
- **Contrats** (`/personnel/contrats/`) : CDI, CDD, stage, vacation, prestation ; un seul contrat en cours par agent ; date de fin obligatoire hors CDI ; « terminer » ou « résilier » plutôt que supprimer.
- **Congés** (`/personnel/conges/`) : l'agent demande pour lui-même (depuis « Mon profil »), le RH approuve ou refuse (motif obligatoire) ; chevauchements refusés ; droit annuel (`CONGE_JOURS_ANNUELS`, 18 jours par défaut) contrôlé à l'approbation ; solde par agent.
- **Planning** (`/personnel/planning/`) : créneaux matin, soir, nuit, garde 24 h par agent, jour et service ; refus d'un agent en congé ou non actif, d'un doublon, d'un autre créneau un jour de garde.
- **Paie** (`/personnel/paie/`) : calcul d'un mois (`calculer`) depuis le contrat (au prorata des jours sous contrat), les primes et les congés sans solde, cotisation sociale salariale (`PAIE_TAUX_COTISATION_SALARIE` 4,2 %, plafond `PAIE_PLAFOND_COTISATION` 750 000 FCFA) ; une fiche validée ne se recalcule plus. Pas encore d'impôt sur le revenu ni d'envoi `paie.calculee` à la comptabilité financière.
- **Tableau de bord RH** (`/personnel/tableau-rh/`) : chiffres de l'accueil RH en un appel.

Droits : le RH et la direction lisent tout et écrivent ; un autre agent ne voit que ses propres contrats, congés, créneaux et fiches validées. Les transactions sont ouvertes sur la base de l'établissement (`router.db_for_write`), pas sur `default` ; même correction dans `ensure_rh_account`.

Écrans : accueil RH refait (chiffres, congés à décider, échéances de contrat, absents du jour, accès rapides) ; pages « Contrats », « Congés », « Planning » (grille de la semaine par service), « Paie » ; dossier RH d'un agent (contrat, congés, paie) depuis la liste du personnel, où les boutons « Papiers » et « Modifier » deviennent des icônes ; onglets « Mes congés », « Mon planning », « Mes fiches de paie » dans « Mon profil ». Les données de démonstration ajoutent des contrats, deux congés et le planning de la semaine aux comptes de démonstration, sans toucher à l'existant.

Vérifié : 29 nouveaux tests ; personnel 150 tests OK ; essai par la passerelle (paie de décembre : 19 fiches, Jean Dupont 650 000 + 60 000 de prime − 29 820 = 680 180 FCFA) ; écrans vus dans Chrome.

- **Ajouté** : `api/rh_views.py`, `api/rh_paie.py`, `api/tests_rh.py`, `Frontend/src/services/rhApi.js`, `Pages/Infrastructure/DossierRhModal.jsx`, `RhPageCadre.jsx`, `RhContratsPage.jsx`, `RhCongesPage.jsx`, `RhPlanningPage.jsx`, `RhPaiePage.jsx`
- **Modifié** : `api/models.py`, `api/urls.py`, `service_personnel/settings.py`, `seed_data.py`, `api/management/commands/ensure_rh_account.py`, `Pages/Infrastructure/RhHomePage.jsx`, `RhPersonnelPage.jsx`, `infrastructureNavLink.js`, `GlobalComponents/MonProfilModal.jsx`, `Router/AppRouter.jsx`, `Router/appRouterPaths.js`, `constants/apiRoutes.js`

## 47. Infrastructures : bâtiment validé par le directeur, étages uniques, numéro de salle déduit, lits réels (HOS-3, SAL-1, SAL-2)

J'ai refait le modèle des infrastructures, que la recette du 29/12 jugeait seulement visuel (D8, P3) :
- **Bâtiment** : statut « demandé », « validé », « rejeté », « hors service » ; l'administrateur demande, le directeur valide (les étages du rez-de-chaussée au dernier niveau sont créés) ou rejette avec motif ; une demande corrigée repart chez le directeur ; un bâtiment validé ne se supprime pas, il se met hors service (refusé si un lit est occupé). Code court (A, B…) attribué s'il n'est pas donné.
- **Étage** : un seul étage par numéro dans un bâtiment (contrainte en base), nom déduit (« Rez-de-chaussée », « 2e étage ») ; seulement dans un bâtiment validé ; supprimable s'il n'a pas de salle.
- **Salle** : numéro calculé depuis l'étage (3e étage → 301, 302…), unique dans l'étage, affiché avec le code du bâtiment (`A-301`) ; étage obligatoire (fini le bâtiment « Hôpital Central » créé en secret) ; supprimable si aucun lit n'est occupé ; liste triée par bâtiment, étage, numéro.
- **Lit** (nouvelle entité) : libre, occupé, en nettoyage, hors service ; créés et retirés avec le nombre de lits de la salle (jamais un lit occupé) ; `POST /lits/occuper/` (409 si le lit n'est pas libre) et `POST /lits/liberer/` (le lit passe en nettoyage) ; « prêt » le remet libre ; places disponibles et statut « occupée » de la salle tenus à jour par les lits.
- **Lien avec le suivi médical** : l'affectation d'un lit à l'hospitalisation (`assigner-chambre`, `confirmer`) occupe d'abord le lit dans les infrastructures ; un lit pris ou des infrastructures muettes refusent l'affectation, rien n'est enregistré. La sortie (validation financière, ou « pas d'hospitalisation ») libère le lit ; un échec n'empêche pas la sortie et est signalé (`avertissement_lit`). Réglage `LITS_INFRASTRUCTURES` (1 par défaut). Le client interne rend maintenant le corps des refus.
- **Reprise des données** (migration 0007, non atomique) : bâtiments existants validés et codés, étage en double du « BATIMENT DE TEST » fusionné, numéros en double renumérotés, un lit libre par lit déclaré (12 lits).

Écrans : page « Infrastructures » refaite (salles et lits avec leurs icônes d'état et actions, bâtiments avec validation du directeur, étages par bâtiment, vue d'ensemble avec les lits) ; formulaires avec messages sous chaque champ, dont la capacité (I2), et l'erreur du serveur dans la fenêtre ; fenêtre de l'infirmière : salles du service ayant un lit libre, vrais lits libres, code de salle affiché (« Chambre 5 » à la place de 301, D8) ; l'ancienne adresse `/admin/room-list` renvoie à la page « Infrastructures » (P4).

Vérifié : infrastructures 92 tests OK (23 nouveaux), suivi médical 6 nouveaux tests OK (les 13 échecs du suivi médical existaient avant, à l'identique) ; essai réel par la passerelle : affectation → lit 2 de A-301 occupé, second séjour sur ce lit refusé (409), sortie → lit en nettoyage, « prêt » → libre ; séjour d'essai supprimé.

- **Ajouté** : `Gestion-Infrastructures/infrastructures/lits.py`, `migrations/0007_lits_batiments_valides_numerotation.py`, `tests_refonte.py`, `Medical-Monitoring/backend/medical_workflow/lits_infrastructures.py`, `medical_workflow/tests/test_lits_infrastructures.py`
- **Modifié** : `infrastructures/models.py`, `serializers.py`, `views.py`, `urls.py`, `tests.py`, `seed_infrastructure.py`, `management/commands/seed_tenant_demo.py`, `Medical-Monitoring/backend/medical_workflow/views.py`, `core/interne/client.py`, `core/interne/routes.py`, `core/settings.py`, `Frontend/src/Pages/AdminViews/AdminChambresPage.jsx`, `Infrastructures/ArborescenceInfrastructures.jsx`, `Pages/Nurse/NurseAssignRoomModal.jsx`, `services/nurseApi.js`, `services/infrastructureApi.js`, `Router/AppRouter.jsx`
- **Supprimé** : `Frontend/src/Pages/AdminViews/AdminHospitalRooms.jsx`

## 48. Interface : corrections de la recette du 29/12

- Fenêtres d'ajout et de modification d'un agent : une seule règle (`constants/regleFormulairePersonnel.js`) ; la catégorie découle du poste et se fige quand les postes proposés sont d'une seule catégorie ; un compte de direction a le service « Administration », figé (P2). Le poste ne change plus par la fenêtre de modification (il fixe le type de compte).
- Page « Personnel » de la direction : comptes de direction en tête, puis par nom ; le RH créé par la commande n'est plus perdu en dernière page (E7).
- Affectation d'un agent à un service : confirmation avant, message après (P6).
- Carte « Compte responsable RH » de l'accueil de l'administrateur : même animation que les accès rapides (R4).
- Messages d'erreur : un refus portant sur un champ « …_id » (ex. `personnel_id`) s'affiche au lieu d'être masqué ; libellés des nouveaux champs.
- Langue (interface commune) : les composants antd et les dates suivent la langue choisie (avant : « December 2026 » à l'écran français) ; la date de l'en-tête aussi. Le sélecteur marche, mais seuls les textes passés par la traduction changent : décision d'équipe à prendre (traduire ou retirer le sélecteur).

- **Ajouté** : `Frontend/src/constants/regleFormulairePersonnel.js`
- **Modifié** : `Pages/AdminViews/Personnel/AddPersonnelModal.jsx`, `EditPersonnelModal.jsx`, `AdminPersonnelPage.jsx`, `AdminHomePage.jsx`, `Pages/Infrastructure/RhServicesPage.jsx`, `Utils/formatApiError.js`, `App.jsx`, `GlobalComponents/AppHeader.jsx`

## 49. Personnel et infrastructures : recette du 30/12, dernières règles du jalon

J'ai traité les remarques de la recette du 30/12 :
- **Changement de poste** (promotion, erreur de saisie) : `POST /personnel/personnel/<id>/changer-poste/`. Chaque poste étant un modèle à part, l'agent est recréé dans le nouveau modèle avec le **même identifiant** : mot de passe, papiers, contrats, congés, créneaux, primes et fiches de paie le suivent. Les comptes de direction en sont exclus. La fenêtre « Modifier » propose le poste et demande toujours une confirmation qui liste les changements.
- **Suppression par le RH** : bouton dans sa liste ; le dossier RH part avec l'agent ; refus si l'agent a des fiches de paie validées (on passe alors son statut à « Licencié » ou « Retraité »).
- **Chef de service** : un chef qui change de service, n'est plus actif ou est supprimé cesse d'être chef (signaux sur les modèles du personnel) ; un changement de poste ne lui retire pas son rôle.
- **Contrats** : poste choisi dans la liste des postes ; début au plus tôt à la date d'embauche ; filtre par type (stagiaires…) ; après l'ajout d'un agent, « Continuer : saisir le contrat » ouvre son dossier RH.
- **Congés** : seulement pendant un contrat en cours qui couvre les dates ; décompte en **jours ouvrables** (ni dimanche ni jour férié fixe : 1/1, 11/2, 1/5, 20/5, 15/8, 25/12), affiché avec le nombre de jours calendaires.
- **Primes** : onglet « Primes » du dossier RH (montant mensuel, motif, période, arrêt) ; une prime entre dans la paie de chaque mois de sa période. Contrôles serveur : montant positif, fin après le début.
- **Planning** : option « Tous les services ».
- **Compte RH créé par la commande** : rattaché au service « Administration », comme à l'écran.
- **Bâtiments** : un étage a un numéro entre 0 et le nombre de niveaux moins un ; le nombre de niveaux d'un bâtiment validé ne change que par le directeur (les étages suivent ; refus si un étage retiré a des salles).
- **Places et lits** (migration 0008) : chaque type de salle dit ce qu'il accueille. **Lits** (chambre d'hospitalisation) : la capacité est le nombre de lits. **Places** (attente, consultation, soins…) : un nombre de places, aucun lit. **Aucun** (magasin) : une capacité libre avec son unité. Reprise : capacité d'une chambre ramenée à ses lits (A-301 : 4 places pour 3 lits → 3) ; lits retirés des salles qui n'en accueillent pas.
- **Statuts d'une salle** : « Disponible » et « Occupée » suivent les lits pour une chambre (« Occupée » ne se pose pas à la main) ; « En maintenance », « Hors service », « Réservée » sont posés par la direction et refusés tant qu'un patient occupe un lit ; une salle réservée ou fermée ne reçoit aucun patient ; un bâtiment hors service ferme toutes ses salles.

Vérifié : personnel 161 tests OK, infrastructures 99 OK, lien des lits 8 OK, contrôle par la passerelle vert ; essais réels : nomination du chef par le RH refusée (403), congé du 1er au 7/03/2027 = 6 jours ouvrables, étage 7 d'un bâtiment de 5 niveaux refusé, salle d'attente A-103 créée avec 10 places et sans lit puis supprimée. La panne « 502 » vue chez l'infirmière venait de la base du suivi médical, arrêtée : `docker start fultang-medical-db-server`.

- **Ajouté** : `service_personnel/api/rh_postes.py`, `Gestion-Infrastructures/infrastructures/migrations/0008_types_salle_lits_ou_places.py`
- **Modifié** : `api/views.py`, `api/models.py`, `api/serializers.py`, `api/rh_views.py`, `api/apps.py`, `api/tests_rh.py`, `api/management/commands/ensure_rh_account.py`, `infrastructures/models.py`, `serializers.py`, `views.py`, `lits.py`, `tests.py`, `tests_refonte.py`, `Frontend/src/Pages/Infrastructure/DossierRhModal.jsx`, `RhPersonnelPage.jsx`, `RhContratsPage.jsx`, `RhPlanningPage.jsx`, `Pages/AdminViews/Personnel/AddPersonnelModal.jsx`, `EditPersonnelModal.jsx`, `AdminServicesPage.jsx`, `AdminChambresPage.jsx`, `Infrastructures/ArborescenceInfrastructures.jsx`, `GlobalComponents/MonProfilModal.jsx`, `services/personnelApi.js`, `services/primesApi.js`
