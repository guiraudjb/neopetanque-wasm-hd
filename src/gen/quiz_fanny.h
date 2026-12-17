/* Généré par tools/gen_quiz_fanny.py : ne pas éditer. */
#ifndef QUIZ_FANNY_H
#define QUIZ_FANNY_H

#define QUIZ_NB_PAYS 115
#define QUIZ_PAR_PAYS 5

/* Textes en ASCII (police arcade, sans accents). voix : clés des fichiers
   assets/wt/quiz/voix/<clé>.mp3 (question, choix 1-3, explication). */
typedef struct {
    const char *question;
    const char *choix[3];
    unsigned char bonne;
    const char *explication;
    const char *voix[5];
} QuizQuestion;

extern const QuizQuestion QUIZ_FANNY[QUIZ_NB_PAYS][QUIZ_PAR_PAYS];
extern const char *const QUIZ_REPLIQUE[QUIZ_NB_PAYS];

#endif
