import React from 'react';
import { SafeAreaView, StyleSheet } from 'react-native';
import EditorScreen from './components/EditorScreen';

export default function App() {
  return (
    <SafeAreaView style={styles.container}>
      <EditorScreen />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#fff' },
});